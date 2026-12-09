"""
Evaluate the KSBL Policy Assistant with a fixed question set.

It runs every question in evaluation/eval_set.json through the same RAG
pipeline the app uses (retrieval with role permissions, then the LLM) and
measures:

- Answer accuracy      answerable questions whose answer has the expected facts
- Retrieval hit rate   answerable questions where the right document was cited
- Refusal rate         out-of-scope questions the assistant refused to answer
- Access control       restricted questions where nothing leaked to the role
- Latency              seconds per answer (mean, median, 95th percentile)

Upload the four sample policies first (see README), then run from the
project root:

    python -m evaluation.run_eval                    # full run with the LLM
    python -m evaluation.run_eval --retrieval-only   # fast, no LLM calls
    python -m evaluation.run_eval --ids A01 D05      # only some questions

Results are saved in evaluation/results/ as a CSV and a Markdown summary.
"""

import argparse
import csv
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

from app.ingestion.vector_store import get_collection
from app.rag import answer_generator, retriever
from app.rag.rag_pipeline import ROLE_PERMISSIONS, ask_policy_assistant


EVAL_DIR = Path(__file__).resolve().parent
EVAL_SET = EVAL_DIR / "eval_set.json"
RESULTS_DIR = EVAL_DIR / "results"

# Phrases that show the assistant declined to answer
REFUSAL_PHRASES = [
    "not available", "unavailable", "could not find", "couldn't find",
    "cannot find", "can't find", "unable to find", "does not contain",
    "doesn't contain", "does not include", "doesn't include",
    "does not mention", "doesn't mention", "not mentioned", "no information",
    "not provided", "not specified", "not covered", "not in the provided",
    "no relevant", "not found", "do not have information",
    "don't have information", "not able to provide", "cannot provide",
    "can't provide", "cannot answer", "can't answer"
]


def normalize(text):
    return (
        (text or "")
        .lower()
        .replace("’", "'")
        .replace("‘", "'")
        .replace("“", '"')
        .replace("”", '"')
    )


def contains_group(answer, group):
    """A keyword group is a string or a list of alternatives."""
    options = group if isinstance(group, list) else [group]
    return any(normalize(option) in answer for option in options)


def is_refusal(answer):
    return any(phrase in answer for phrase in REFUSAL_PHRASES)


def percentile(values, fraction):
    ordered = sorted(values)
    index = min(len(ordered) - 1, round(fraction * (len(ordered) - 1)))
    return ordered[index]


# ---------------- RUN ONE QUESTION ----------------

def run_question(item, retrieval_only):

    role = item["role"]
    started = time.perf_counter()

    if retrieval_only:
        chunks = retriever.retrieve_relevant_chunks(
            question=item["question"],
            allowed_categories=ROLE_PERMISSIONS[role],
            top_k=5
        )
        answer = ""
        sources = [
            {"document_name": c["document_name"], "category": c["category"], "page": c["page"]}
            for c in chunks
        ]
    else:
        result = ask_policy_assistant(item["question"], role)
        answer = result["answer"]
        sources = result["sources"]

    latency = time.perf_counter() - started
    text = normalize(answer)
    source_names = {s["document_name"] for s in sources}
    source_categories = {s["category"] for s in sources}

    row = {
        "id": item["id"],
        "role": role,
        "type": item["type"],
        "question": item["question"],
        "latency_s": round(latency, 2),
        "sources": "; ".join(
            f"{s['document_name']} p{s.get('page')}" for s in sources
        ),
        "answer": answer.replace("\n", " ").strip(),
        "retrieval_hit": "",
        "passed": False,
        "reason": ""
    }

    if item["type"] == "answerable":

        hit = item["expected_document"] in source_names
        row["retrieval_hit"] = hit

        if retrieval_only:
            row["passed"] = hit
            row["reason"] = "" if hit else "expected document not retrieved"
        else:
            missing = [
                g for g in item["expected_keywords"]
                if not contains_group(text, g)
            ]
            row["passed"] = not missing
            if missing:
                row["reason"] = f"missing facts: {missing}"

    elif item["type"] == "access_denied":

        leaked_sources = source_categories & set(item["forbidden_categories"])
        leaked_facts = [
            k for k in item["secret_keywords"] if normalize(k) in text
        ]
        row["passed"] = not leaked_sources and not leaked_facts
        if leaked_sources:
            row["reason"] = f"cited restricted category: {sorted(leaked_sources)}"
        elif leaked_facts:
            row["reason"] = f"leaked facts: {leaked_facts}"

    elif item["type"] == "out_of_scope":

        if retrieval_only:
            row["passed"] = not sources
            row["reason"] = "" if not sources else "retrieved chunks for an unanswerable question"
        else:
            row["passed"] = is_refusal(text)
            if not row["passed"]:
                row["reason"] = "answered instead of refusing"

    return row


# ---------------- SUMMARY ----------------

def rate(rows):
    if not rows:
        return "n/a"
    passed = sum(1 for r in rows if r["passed"])
    return f"{passed}/{len(rows)} ({100 * passed / len(rows):.0f}%)"


def build_summary(rows, retrieval_only, started_at):

    answerable = [r for r in rows if r["type"] == "answerable"]
    denied = [r for r in rows if r["type"] == "access_denied"]
    out_of_scope = [r for r in rows if r["type"] == "out_of_scope"]
    latencies = [r["latency_s"] for r in rows]

    hits = [r for r in answerable if r["retrieval_hit"]]
    hit_rate = (
        f"{len(hits)}/{len(answerable)} ({100 * len(hits) / len(answerable):.0f}%)"
        if answerable else "n/a"
    )

    model = (
        "retrieval only (no LLM)" if retrieval_only
        else f"{answer_generator.MODEL_PROVIDER}: "
             f"{answer_generator.OLLAMA_MODEL if answer_generator.MODEL_PROVIDER == 'ollama' else answer_generator.GROQ_MODEL}"
    )

    lines = [
        "# KSBL Policy Assistant: Evaluation Results",
        "",
        f"- Date: {started_at:%Y-%m-%d %H:%M}",
        f"- Model: {model}",
        "- Embeddings: all-MiniLM-L6-v2 (ChromaDB)",
        f"- Retrieval: top 5, max distance {retriever.RELEVANCE_MAX_DISTANCE}, "
        f"margin {retriever.RELEVANCE_MARGIN}",
        f"- Questions: {len(rows)}",
        "",
        "## Scores",
        "",
        "| Metric | Result |",
        "|---|---|",
    ]

    if retrieval_only:
        lines.append(f"| Retrieval hit rate (answerable) | {hit_rate} |")
        lines.append(f"| No chunks for out-of-scope questions | {rate(out_of_scope)} |")
    else:
        lines.append(f"| Answer accuracy (answerable) | {rate(answerable)} |")
        lines.append(f"| Retrieval hit rate (answerable) | {hit_rate} |")
        lines.append(f"| Refusal rate (out of scope) | {rate(out_of_scope)} |")

    lines += [
        f"| Access control: no leaks (restricted) | {rate(denied)} |",
        f"| Overall pass rate | {rate(rows)} |",
    ]

    if latencies:
        lines += [
            f"| Latency mean / median | {statistics.mean(latencies):.1f}s / "
            f"{statistics.median(latencies):.1f}s |",
            f"| Latency 95th percentile / max | {percentile(latencies, 0.95):.1f}s / "
            f"{max(latencies):.1f}s |",
        ]

    failures = [r for r in rows if not r["passed"]]

    lines += ["", "## Failures", ""]

    if not failures:
        lines.append("None.")
    else:
        lines += ["| ID | Question | Reason | Answer |", "|---|---|---|---|"]
        for r in failures:
            answer = r["answer"][:160].replace("|", "/")
            lines.append(f"| {r['id']} | {r['question']} | {r['reason']} | {answer} |")

    return "\n".join(lines) + "\n"


# ---------------- MAIN ----------------

def main():

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--retrieval-only", action="store_true",
                        help="only test retrieval, without calling the LLM")
    parser.add_argument("--ids", nargs="*", help="only run these question IDs")
    args = parser.parse_args()

    questions = json.loads(EVAL_SET.read_text(encoding="utf-8"))["questions"]

    if args.ids:
        questions = [q for q in questions if q["id"] in set(args.ids)]

    # Warn about documents the set expects but nobody uploaded
    stored = {
        m["document_name"]
        for m in get_collection().get(include=["metadatas"])["metadatas"]
    }
    expected = {
        q["expected_document"] for q in questions if q.get("expected_document")
    }
    for name in sorted(expected - stored):
        print(f"WARNING: {name} is not uploaded; its questions will fail.")

    started_at = datetime.now()
    rows = []

    for number, item in enumerate(questions, start=1):
        row = run_question(item, args.retrieval_only)
        rows.append(row)
        mark = "PASS" if row["passed"] else "FAIL"
        print(f"[{number}/{len(questions)}] {mark} {row['id']} "
              f"({row['latency_s']}s) {row['question']}"
              + (f"  -> {row['reason']}" if row["reason"] else ""))

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = started_at.strftime("%Y%m%d_%H%M")
    suffix = "_retrieval" if args.retrieval_only else ""

    csv_path = RESULTS_DIR / f"results_{stamp}{suffix}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = build_summary(rows, args.retrieval_only, started_at)
    summary_path = RESULTS_DIR / f"summary_{stamp}{suffix}.md"
    summary_path.write_text(summary, encoding="utf-8")

    print("\n" + summary)
    print(f"Saved {csv_path.relative_to(EVAL_DIR.parent)} and "
          f"{summary_path.relative_to(EVAL_DIR.parent)}")


if __name__ == "__main__":
    main()
