"""Evaluation runner.

Calls core.rag and engine.chat in-process, not over HTTP, so retrieval and
generation can be timed and scored separately. Cost: the API layer is not
exercised here; desktop/tests covers that.

Usage:
    python -m eval --dataset pushdo_incident --backend stub
    python -m eval --dataset pushdo_incident --backend llama --out eval/results
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile
import time
from typing import Dict, List, Optional

_EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_EVAL_DIR)


def installed_models_dir() -> str:
    """Where the app keeps its GGUFs, matching core/config.py's default."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "Fortis", "models")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "Fortis", "models")


def bootstrap(backend: str, rag_level: str, data_dir: Optional[str] = None,
              models_dir: Optional[str] = None) -> str:
    """Env vars the app reads at import time. Must run before core.config is
    imported. Defaults to a throwaway data dir so a run cannot alter the
    install it is measuring."""
    root = data_dir or tempfile.mkdtemp(prefix="fortis-eval-")
    os.environ["FORTIS_DATA_DIR"] = root
    os.environ["DB_PATH"] = os.path.join(root, "engagements.sqlite3")
    os.environ["CHROMA_PERSIST_DIR"] = os.path.join(root, "chroma")
    os.environ["UPLOAD_DIR"] = os.path.join(root, "uploads")
    os.environ["REPORT_DIR"] = os.path.join(root, "reports")
    # Not isolated for a real run: the GGUF is read-only. Must be set
    # explicitly, since FORTIS_DATA_DIR above already moved the default.
    if models_dir:
        os.environ["FORTIS_MODELS_DIR"] = models_dir
    elif backend == "stub":
        os.environ["FORTIS_MODELS_DIR"] = os.path.join(root, "models")
    else:
        os.environ["FORTIS_MODELS_DIR"] = installed_models_dir()
    os.environ["FORTIS_LLM_BACKEND"] = backend
    os.environ["RAG_LEVEL"] = rag_level
    if backend == "stub":
        # Offline embeddings, so a stub run needs no network.
        os.environ.setdefault("EMBEDDING_BACKEND", "hash-stub")
        os.environ.setdefault("RERANK_BACKEND", "none")
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    return root


def load_dataset(name: str) -> dict:
    path = name if os.path.isfile(name) else os.path.join(_EVAL_DIR, "datasets", f"{name}.json")
    with io.open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    data["_path"] = path
    return data


def _resolve(relative: str) -> str:
    return os.path.normpath(os.path.join(_EVAL_DIR, relative))


def ingest_documents(dataset: dict):
    """Fresh engagement + ingested documents.

    Returns (engagement_id, source_text, distractor_text). The two texts are
    kept apart so contamination can be told from fabrication."""
    from core import store, vectorstore
    from core.frameworks import seed_all_frameworks
    from core.ingestion import extract_text, chunk_text_enriched

    # The app does both at startup. Without the seed, framework retrieval
    # returns nothing and the citation metrics measure an empty corpus.
    store.init_db()
    seed_all_frameworks()

    engagement = store.create_engagement(
        client_name="Evaluation",
        engagement_name="Harness run: " + dataset["name"],
        notes=dataset.get("provenance", ""),
    )
    engagement_id = engagement["id"] if isinstance(engagement, dict) else engagement

    def _ingest(rel: str) -> str:
        path = _resolve(rel)
        text = extract_text(path)
        if not text.strip():
            raise RuntimeError("No extractable text in " + path)
        display = os.path.basename(path)
        vectorstore.add_user_document_chunks(
            engagement_id, display, chunk_text_enriched(text, display)
        )
        return text

    answer_bearing = [dataset["document"]] + list(dataset.get("extra_documents", []))
    source_parts = [_ingest(rel) for rel in answer_bearing]
    distractor_parts = [_ingest(rel) for rel in dataset.get("distractors", [])]

    return engagement_id, "\n\n".join(source_parts), "\n\n".join(distractor_parts)


async def answer_one(engagement_id: str, question: str, role: Optional[str]) -> Dict[str, object]:
    """One question, retrieval and generation timed separately."""
    from core import rag
    from engine import chat

    t0 = time.perf_counter()
    context = rag.build_context_block(engagement_id, question)
    t_retrieval = (time.perf_counter() - t0) * 1000.0

    messages = rag.build_chat_messages(engagement_id, question, history=[], role=role)

    t1 = time.perf_counter()
    answer = await chat(messages)
    t_generation = (time.perf_counter() - t1) * 1000.0

    return {
        "context": context,
        "answer": answer,
        "retrieval_ms": round(t_retrieval, 1),
        "generation_ms": round(t_generation, 1),
    }


def score_one(record: dict, question: dict, source_text: str, distractor_text: str,
              corpus_ids) -> dict:
    from . import metrics

    answer = record["answer"]
    grounding = "\n".join([source_text, distractor_text, record["context"],
                            question["question"]])

    out = {
        "id": question["id"],
        "category": question.get("category"),
        "question": question["question"],
        "answer": answer,
        "retrieval_ms": record["retrieval_ms"],
        "generation_ms": record["generation_ms"],
        "retrieval_hit": metrics.retrieval_hit(record["context"], question.get("expected_source_section", "")),
        "refused": metrics.is_refusal(answer),
        # Kept so a retrieval score can be audited, truncated to stay readable.
        "context_chars": len(record["context"]),
        "context_excerpt": record["context"][:1200],
    }
    out.update(metrics.citation_scores(answer, question.get("expected_controls", []), corpus_ids))
    out.update(metrics.keyfact_recall(answer, question.get("key_facts", [])))
    out.update(metrics.fabricated_iocs(answer, grounding))
    out.update(metrics.contamination(answer, source_text, distractor_text))
    return out


def aggregate(results: List[dict]) -> dict:
    from .metrics import Aggregate

    aggs = {
        "keyfact_recall": Aggregate("Key-fact recall"),
        "citation_precision": Aggregate("Citation precision"),
        "citation_recall": Aggregate("Citation recall"),
        "citation_f1": Aggregate("Citation F1"),
        "fabrication_rate": Aggregate("IOC fabrication rate"),
        "retrieval_ms": Aggregate("Retrieval latency (ms)"),
        "generation_ms": Aggregate("Generation latency (ms)"),
    }
    for r in results:
        for key, agg in aggs.items():
            agg.add(r.get(key))

    # Precision covers every question that cited anything; recall and F1 only
    # those with expected controls. Different denominators, so the table shows
    # each n and a corpus-level precision alongside the mean.
    total_cited = sum(len(r.get("cited", [])) for r in results)
    total_valid = sum(len(r.get("valid", [])) for r in results)
    summary_micro = (total_valid / total_cited) if total_cited else None

    n = len(results)
    hits = sum(1 for r in results if r["retrieval_hit"])
    refusals = sum(1 for r in results if r["refused"])
    fabricated = sum(1 for r in results if r.get("iocs_fabricated", 0) > 0)

    summary = {k: a.mean for k, a in aggs.items()}
    summary["_n"] = {k: len(a.values) for k, a in aggs.items()}
    summary["citation_precision_micro"] = summary_micro
    summary["control_ids_cited"] = total_cited
    summary["control_ids_valid"] = total_valid
    summary["control_ids_fabricated"] = sorted(
        {f for r in results for f in r.get("fabricated", [])}
    )
    summary["retrieval_recall_at_k"] = hits / n if n else None
    summary["refusal_rate"] = refusals / n if n else None
    summary["answers_with_fabricated_ioc"] = fabricated / n if n else None
    borrowed = sum(1 for r in results if r.get("contamination_count", 0) > 0)
    summary["answers_with_borrowed_ioc"] = borrowed / n if n else None
    summary["n_questions"] = n
    return summary


def render_table(dataset_name: str, config: dict, summary: dict) -> str:
    def pct(value):
        return "n/a" if value is None else "{:5.1f}%".format(value * 100)

    def ms(value):
        return "n/a" if value is None else "{:8.1f} ms".format(value)

    lines = [
        "",
        "=" * 74,
        "Fortis evaluation: " + dataset_name,
        "backend={}  rag_level={}  role={}  n={}".format(
            config["backend"], config["rag_level"], config["role"] or "default",
            summary["n_questions"]),
        "=" * 74,
    ]
    ns = summary.get("_n", {})

    def n_of(key):
        v = ns.get(key)
        return ("n=%d" % v) if v is not None else ""

    rows = [
        ("Key-fact recall", pct(summary["keyfact_recall"]), "gold facts reproduced  " + n_of("keyfact_recall")),
        ("Retrieval recall@k", pct(summary["retrieval_recall_at_k"]), "answer-bearing section retrieved"),
        ("Citation precision", pct(summary["citation_precision"]), "mean per question  " + n_of("citation_precision")),
        ("  same, over all IDs", pct(summary.get("citation_precision_micro")),
         "%d of %d cited IDs exist" % (summary.get("control_ids_valid", 0), summary.get("control_ids_cited", 0))),
        ("Citation recall", pct(summary["citation_recall"]), "expected control IDs cited  " + n_of("citation_recall")),
        ("Citation F1", pct(summary["citation_f1"]), "not comparable to the rows above  " + n_of("citation_f1")),
        ("IOC fabrication rate", pct(summary["fabrication_rate"]), "indicators cited that are unsupported"),
        ("Answers w/ bad IOC", pct(summary["answers_with_fabricated_ioc"]), "answers with at least one"),
        ("Answers w/ wrong-case IOC", pct(summary["answers_with_borrowed_ioc"]), "indicator from a distractor report"),
        ("Refusal rate", pct(summary["refusal_rate"]), "questions declined, not answered"),
        ("Retrieval latency", ms(summary["retrieval_ms"]), "mean, per question"),
        ("Generation latency", ms(summary["generation_ms"]), "mean, per question"),
    ]
    width = max(len(r[0]) for r in rows)
    for label, value, note in rows:
        lines.append("  " + label.ljust(width) + "  " + value.rjust(9) + "   " + note)
    lines.append("=" * 74)
    return "\n".join(lines)


def run(dataset_name: str, backend: str, rag_level: str, role: Optional[str],
        out_dir: Optional[str], limit: Optional[int], data_dir: Optional[str],
        models_dir: Optional[str] = None) -> dict:
    import asyncio

    root = bootstrap(backend, rag_level, data_dir, models_dir)
    dataset = load_dataset(dataset_name)

    from . import metrics
    corpus_ids = metrics.all_framework_ids()

    engagement_id, source_text, distractor_text = ingest_documents(dataset)

    questions = dataset["questions"][:limit] if limit else dataset["questions"]
    results: List[dict] = []

    async def _run_all():
        for q in questions:
            print("  [{}] {}...".format(q["id"], q["question"][:58]), flush=True)
            record = await answer_one(engagement_id, q["question"], role)
            results.append(score_one(record, q, source_text, distractor_text, corpus_ids))

    asyncio.run(_run_all())

    summary = aggregate(results)
    model = None
    if backend != "stub":
        try:
            from engine.llama_engine import current_model_path
            model = os.path.basename(current_model_path() or "") or None
        except Exception:
            pass

    # Only names, never absolute paths: these files are committed, and a home
    # directory would go public with them.
    config = {
        "backend": backend,
        "model": model,
        "rag_level": rag_level,
        "role": role,
        "dataset": dataset["name"],
        "dataset_file": os.path.basename(dataset["_path"]),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }

    payload = {"config": config, "summary": summary, "results": results}

    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(out_dir, "{}-{}-{}.json".format(dataset["name"], backend, stamp))
        with io.open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        print("\nWrote " + path)

    print(render_table(dataset["name"], config, summary))
    return payload


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m eval",
        description="Reproducible evaluation of Fortis retrieval and answer quality.",
    )
    parser.add_argument("--dataset", default="pushdo_incident",
                        help="dataset name in eval/datasets, or a path to a JSON file")
    parser.add_argument("--backend", default="stub", choices=["stub", "llama", "auto"],
                        help="stub for wiring and CI, llama for real numbers")
    parser.add_argument("--rag-level", default="standard", choices=["basic", "standard", "full"])
    parser.add_argument("--role", default=None,
                        help="analyst persona: general, grc, code, osint, cti")
    parser.add_argument("--out", default=None, help="directory to write the JSON result into")
    parser.add_argument("--limit", type=int, default=None, help="run only the first N questions")
    parser.add_argument("--data-dir", default=None,
                        help="data directory to use; a throwaway one is created when omitted")
    parser.add_argument("--models-dir", default=None,
                        help="where the GGUF lives; defaults to the installed Fortis models directory")
    args = parser.parse_args(argv)

    run(args.dataset, args.backend, args.rag_level, args.role, args.out, args.limit,
        args.data_dir, args.models_dir)
    return 0
