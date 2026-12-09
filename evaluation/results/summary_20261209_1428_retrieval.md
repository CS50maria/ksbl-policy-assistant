# KSBL Policy Assistant: Evaluation Results

- Date: 2026-12-09 14:28
- Model: retrieval only (no LLM)
- Embeddings: all-MiniLM-L6-v2 (ChromaDB)
- Retrieval: top 5, max distance 0.8, margin 0.15
- Questions: 42

## Scores

| Metric | Result |
|---|---|
| Retrieval hit rate (answerable) | 32/32 (100%) |
| No chunks for out-of-scope questions | 3/5 (60%) |
| Access control: no leaks (restricted) | 5/5 (100%) |
| Overall pass rate | 40/42 (95%) |
| Latency mean / median | 0.0s / 0.0s |
| Latency 95th percentile / max | 0.0s / 0.1s |

## Failures

| ID | Question | Reason | Answer |
|---|---|---|---|
| O03 | What is the hostel fee per month? | retrieved chunks for an unanswerable question |  |
| O04 | Is there a parking allowance for faculty? | retrieved chunks for an unanswerable question |  |
