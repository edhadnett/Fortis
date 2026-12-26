"""Checks framework control IDs in a reply against the shipped corpus.

    unknown     in no framework file            -> invented
    ungrounded  exists but was not retrieved    -> recalled, not read

Only unknown IDs are flagged. The persona allows citing known controls from the
model's own knowledge, so ungrounded ones are reported and left alone.
"""
from __future__ import annotations

import io
import json
import os
import re
from typing import Dict, List, Sequence, Set

_FRAMEWORK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frameworks")

# One pattern per framework family. These match IDs that do not exist on
# purpose: right shape plus absent from the corpus means invented.
_ID_PATTERNS: Sequence[re.Pattern] = (
    re.compile(r"\bCWE-\d{1,4}\b"),
    re.compile(r"\bTA?\d{4}(?:\.\d{3})?\b"),
    re.compile(r"\bA\d{2}:\d{4}\b"),
    re.compile(r"\bA\.\d{1,2}\.\d{1,2}\b"),
    re.compile(r"\b(?:GV|ID|PR|DE|RS|RC)\.[A-Z]{2}(?:-\d{1,2})?\b"),
    re.compile(r"\bCIS-\d{1,2}\b"),
    re.compile(r"\bArt\.\s?\d{1,3}\b"),
    re.compile(r"\bReq\s?\d{1,2}\b"),
    re.compile(r"\bCC\d(?:\.\d)?\b"),
    # No trailing \b: it cannot match after a bracket, which dropped all HIPAA.
    re.compile(r"\b164\.\d{3}\([a-z]\)\(\d\)"),
    # 800-53. Digits capped at 3 so a case ref like IR-2017 is not a control.
    re.compile(r"\b(?!CIS|CWE)[A-Z]{2}-\d{1,3}(?:\(\d{1,2}\))?\b"),
)

_cache: Dict[str, Set[str]] = {}


def framework_ids(framework_dir: str = _FRAMEWORK_DIR) -> Set[str]:
    """Every control ID in the corpus, normalised and cached."""
    if framework_dir in _cache:
        return _cache[framework_dir]
    ids: Set[str] = set()
    for name in sorted(os.listdir(framework_dir)):
        if not name.endswith(".json"):
            continue
        with io.open(os.path.join(framework_dir, name), encoding="utf-8") as fh:
            rows = json.load(fh)
        ids |= {normalise(r["id"]) for r in rows if isinstance(r, dict) and r.get("id")}
    _cache[framework_dir] = ids
    return ids


def normalise(control_id: str) -> str:
    return re.sub(r"\s+", "", (control_id or "").strip().upper())


def extract_control_ids(text: str) -> List[str]:
    """Control IDs in the text, de-duplicated, first-seen order."""
    seen: Dict[str, None] = {}
    for pattern in _ID_PATTERNS:
        for match in pattern.finditer(text or ""):
            token = re.sub(r"^(Art\.|Req)\s+", r"\1", match.group(0).strip())
            seen.setdefault(token, None)
    return list(seen)


def audit(answer: str, context: str = "") -> Dict[str, object]:
    """Sorts the cited IDs into known/unknown and grounded/ungrounded."""
    corpus = framework_ids()
    context_ids = {normalise(c) for c in extract_control_ids(context)}

    known, unknown, ungrounded = [], [], []
    for cid in extract_control_ids(answer):
        if normalise(cid) not in corpus:
            unknown.append(cid)
            continue
        known.append(cid)
        if context_ids and normalise(cid) not in context_ids:
            ungrounded.append(cid)

    return {
        "cited": known + unknown,
        "known": known,
        "unknown": unknown,
        "ungrounded": ungrounded,
        "precision": (len(known) / (len(known) + len(unknown))) if (known or unknown) else None,
    }


# Lets a scorer strip this warning before counting citations, since it names
# the bad ID itself.
WARNING_MARKER = "> **Unverified references.**"

_WARNING = (
    "\n\n" + WARNING_MARKER + " {ids} could not be matched to any control "
    "in this deployment's framework corpus and should be confirmed against the "
    "published standard before this is relied on."
)


def annotate(answer: str, context: str = "") -> str:
    """Appends a warning naming any ID that is in no framework file. Warns
    rather than deletes: removing it would break the sentence and hide the
    failure from the analyst."""
    result = audit(answer, context)
    unknown = result["unknown"]
    if not unknown:
        return answer
    ids = ", ".join("`%s`" % u for u in unknown)
    return answer + _WARNING.format(ids=ids)
