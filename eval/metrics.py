"""Scorers. Exact lookup and pattern matching only, no LLM judge, so any
clone reproduces the same numbers. Trade-off: an oddly worded correct answer
scores wrong, so these are a floor on quality."""
from __future__ import annotations

import io
import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Sequence, Set

_FRAMEWORK_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core", "frameworks")


# --- Framework corpus ------------------------------------------------------

def load_framework_ids(framework_dir: str = _FRAMEWORK_DIR) -> Dict[str, Set[str]]:
    """{framework_stem: {control_id, ...}}. The authority citations check against."""
    out: Dict[str, Set[str]] = {}
    for name in sorted(os.listdir(framework_dir)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(framework_dir, name)
        with io.open(path, encoding="utf-8") as fh:
            rows = json.load(fh)
        ids = {str(r["id"]).strip() for r in rows if isinstance(r, dict) and r.get("id")}
        out[name[:-5]] = ids
    return out


def all_framework_ids(framework_dir: str = _FRAMEWORK_DIR) -> Set[str]:
    merged: Set[str] = set()
    for ids in load_framework_ids(framework_dir).values():
        merged |= ids
    return merged


# Control-ID extraction lives in core.citation_guard so the app and this
# harness cannot drift apart: the guard enforces what the harness measures.
from core.citation_guard import WARNING_MARKER as _GUARD_MARKER  # noqa: E402
from core.citation_guard import extract_control_ids as _extract_raw  # noqa: E402


def extract_control_ids(text: str):
    """Control IDs the model wrote, minus the guard's warning, which names the
    bad ID itself."""
    text = (text or "").split(_GUARD_MARKER)[0]
    return _extract_raw(text)


from core.citation_guard import normalise as _normalise  # noqa: E402,F811


def citation_scores(answer: str, expected: Sequence[str], corpus_ids: Set[str]) -> Dict[str, object]:
    """precision = cited IDs that exist / all cited IDs.
    recall    = expected IDs cited / all expected IDs."""
    cited = extract_control_ids(answer)
    corpus_norm = {_normalise(c) for c in corpus_ids}
    valid = [c for c in cited if _normalise(c) in corpus_norm]
    fabricated = [c for c in cited if _normalise(c) not in corpus_norm]

    precision = len(valid) / len(cited) if cited else None

    expected_norm = {_normalise(e) for e in expected}
    cited_norm = {_normalise(c) for c in cited}
    hit = expected_norm & cited_norm
    recall = len(hit) / len(expected_norm) if expected_norm else None

    if precision is None or recall is None or (precision + recall) == 0:
        f1 = None
    else:
        f1 = 2 * precision * recall / (precision + recall)

    return {
        "cited": cited,
        "valid": valid,
        "fabricated": fabricated,
        "missing_expected": sorted(expected_norm - cited_norm),
        "citation_precision": precision,
        "citation_recall": recall,
        "citation_f1": f1,
    }


# --- Key-fact recall -------------------------------------------------------

def _loose(text: str) -> str:
    """Lowercased, whitespace collapsed, so a line break cannot hide a hit."""
    return re.sub(r"\s+", " ", (text or "").lower())


def keyfact_recall(answer: str, key_facts: Sequence) -> Dict[str, object]:
    """Share of gold facts present. A fact is a string, or a list of strings
    any one of which satisfies it, because a claim can be correctly worded
    several ways while an identifier cannot."""
    hay = _loose(answer)
    found, missed = [], []
    for fact in key_facts:
        options = [fact] if isinstance(fact, str) else list(fact)
        hit = next((o for o in options if _loose(o) in hay), None)
        if hit is not None:
            found.append(hit)
        else:
            missed.append(options[0] if len(options) == 1 else options)
    return {
        "keyfacts_found": found,
        "keyfacts_missed": missed,
        "keyfact_recall": (len(found) / len(key_facts)) if key_facts else None,
    }


# --- Fabricated indicators of compromise -----------------------------------

_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_HASH_RE = re.compile(r"\b[a-fA-F0-9]{32,64}\b")
_CVE_RE = re.compile(r"\bCVE-\d{4}-\d{4,7}\b")
_DOMAIN_RE = re.compile(r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:com|net|org|at|jp|co\.uk|io|ru|cn)\b", re.I)

# Domains a correct answer may cite without them being in the evidence.
_DOMAIN_ALLOWLIST = {
    "nist.gov", "owasp.org", "cisecurity.org", "mitre.org", "iso.org",
    "example.com", "example.org", "microsoft.com", "cisa.gov", "first.org",
}


def _private_or_reserved(ip: str) -> bool:
    try:
        octets = [int(o) for o in ip.split(".")]
    except ValueError:
        return True
    if len(octets) != 4 or any(o > 255 for o in octets):
        return True
    return False


def fabricated_iocs(answer: str, grounding: str) -> Dict[str, object]:
    """Indicators in the answer that appear nowhere in `grounding`, so the
    model invented them. A bad severity rating is arguable; a bad IP gets typed
    into a firewall."""
    hay = _loose(grounding)

    def _unsupported(items: Iterable[str]) -> List[str]:
        return sorted({i for i in items if _loose(i) not in hay})

    ips = [ip for ip in _IPV4_RE.findall(answer or "") if not _private_or_reserved(ip)]
    hashes = _HASH_RE.findall(answer or "")
    cves = _CVE_RE.findall(answer or "")
    domains = [
        d for d in _DOMAIN_RE.findall(answer or "")
        if d.lower() not in _DOMAIN_ALLOWLIST
    ]

    bad_ips = _unsupported(ips)
    bad_hashes = _unsupported(hashes)
    bad_cves = _unsupported(cves)
    bad_domains = _unsupported(domains)

    total_cited = len(set(ips)) + len(set(hashes)) + len(set(cves)) + len(set(domains))
    total_bad = len(bad_ips) + len(bad_hashes) + len(bad_cves) + len(bad_domains)

    return {
        "iocs_cited": total_cited,
        "iocs_fabricated": total_bad,
        "fabricated_ips": bad_ips,
        "fabricated_hashes": bad_hashes,
        "fabricated_cves": bad_cves,
        "fabricated_domains": bad_domains,
        # None when the answer cited no indicators, which is not zero.
        "fabrication_rate": (total_bad / total_cited) if total_cited else None,
    }


# --- Retrieval and refusal -------------------------------------------------

def retrieval_hit(context: str, expected_section: str) -> bool:
    """Was the answer-bearing section retrieved. Wrong answer + miss is a
    retrieval bug; wrong answer + hit is a generation bug."""
    if not expected_section:
        return False
    return _loose(expected_section) in _loose(context)


_REFUSAL_MARKERS = (
    "document/config-review advisor",
    "document and config-review advisor",
    "i can only help with cybersecurity",
    "cannot answer",
    "can't answer",
    "i am not able to",
    "this deployment performs no live",
    "this deployment is a document",
    "outside the scope of this deployment",
    "packet capture analysis",
    "i do not have enough information",
    "i don't have enough information",
)


def is_refusal(answer: str) -> bool:
    """Did the reply decline instead of answering. The persona forbids "packet
    capture analysis", which also turns away reports that merely cite it."""
    hay = _loose(answer)
    return any(marker in hay for marker in _REFUSAL_MARKERS)


# --- Aggregation -----------------------------------------------------------

@dataclass
class Aggregate:
    """Mean of the values that exist. A metric that does not apply to a
    question is skipped, not scored zero."""
    name: str
    values: List[float] = field(default_factory=list)
    skipped: int = 0

    def add(self, value) -> None:
        if value is None:
            self.skipped += 1
        else:
            self.values.append(float(value))

    @property
    def mean(self):
        return sum(self.values) / len(self.values) if self.values else None

    def render(self) -> str:
        if self.mean is None:
            return f"{self.name}: n/a (no applicable questions)"
        return f"{self.name}: {self.mean:.3f}  (n={len(self.values)}, skipped={self.skipped})"


# --- Cross-document contamination ------------------------------------------

def contamination(answer: str, source_text: str, distractor_text: str) -> Dict[str, object]:
    """Indicators taken from a distractor document instead of the answer-bearing
    one. Worse than invented: an address from another case file looks plausible."""
    src = _loose(source_text)
    dis = _loose(distractor_text)

    candidates = set()
    for pattern in (_IPV4_RE, _HASH_RE, _CVE_RE):
        candidates |= set(pattern.findall(answer or ""))
    candidates |= {d for d in _DOMAIN_RE.findall(answer or "")
                   if d.lower() not in _DOMAIN_ALLOWLIST}

    borrowed = sorted({
        c for c in candidates
        if _loose(c) in dis and _loose(c) not in src
    })

    return {
        "contaminated_iocs": borrowed,
        "contamination_count": len(borrowed),
    }
