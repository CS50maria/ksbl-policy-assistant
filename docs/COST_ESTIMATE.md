# Cost estimate: KSBL Policy Assistant

Estimates for running the assistant for KSBL. All figures are rough and
should be checked against current provider prices before a decision.

## What one question uses

Measured on the sample policies with the evaluation questions:

| Item | Size |
|---|---|
| Prompt (rules + up to 5 policy chunks + question) | ~2,500 characters on average, ~4,300 at most → about **620 tokens** (max ~1,100) |
| Earlier conversation (follow-ups, up to 4 messages) | up to ~2,400 characters → up to ~600 tokens |
| Answer | ~80–200 tokens |
| **Planning figure** | **1,000 input + 150 output tokens per question** |

Embeddings (`all-MiniLM-L6-v2`) run locally on the server's CPU and cost
nothing per question. The ChromaDB index for the four sample policies is
under 1 MB; even 200 real policy documents would stay well under 100 MB.

## Usage assumption

| | Value |
|---|---|
| Users (students + faculty + staff) | ~2,000 |
| Active users per month | 50% |
| Questions per active user per month | 10 |
| **Questions per month** | **~10,000** (peaks near exams and registration) |

## Option A: Groq (online model)

Groq lists `openai/gpt-oss-20b` at about **$0.075 per million input tokens
and $0.30 per million output tokens**. Its launch price was $0.10 / $0.50;
the higher figure is used below, to be safe.

| | Calculation | Per month |
|---|---|---|
| Input tokens | 10,000 × 1,000 = 10 M × $0.10 | $1.00 |
| Output tokens | 10,000 × 150 = 1.5 M × $0.50 | $0.75 |
| **LLM total** | | **≈ $2 / month** (≈ $0.0002 per question) |
| Server for API, website, ChromaDB (2 vCPU, 4 GB RAM cloud VM) | | $15–30 |
| Domain + HTTPS certificate (Let's Encrypt is free) | | $0–2 |
| **Total** | | **≈ $20–35 / month** |

Even at 10× the usage (100,000 questions), the model costs about $20 a
month. Response time: about 1–3 seconds. Trade-off: questions and policy
excerpts are sent to Groq (see `SECURITY_PRIVACY.md`).

## Option B: Ollama (local model, everything stays on campus)

No per-question fees; the cost is the hardware.

| Setup | Response time (measured / expected) | Cost |
|---|---|---|
| Laptop CPU, `qwen2.5:3b` (our demo) | **22 s average, 48 s worst** (evaluation run) | existing laptop |
| Campus server with a mid-range GPU (e.g. 16 GB VRAM), `qwen2.5:7b` or `llama3.1:8b` | 2–5 s, better answers | one-time ~$1,500–2,500 + electricity (~$10–20 / month) |
| Cloud GPU VM | 2–5 s | ~$300–700 / month if always on, so far more than Groq at this scale |

A CPU-only server handles only about 2–3 questions a minute with a 3B model,
which is too slow for exam-week peaks.

## Recommendation

- **Pilot / course demo:** Ollama on a laptop (free) or Groq's free tier.
- **Real use at KSBL:** Groq plus one small VM (**≈ $20–35 / month**) is the
  cheapest and fastest option, *if* the university accepts sending policy
  excerpts and questions to Groq. If data must stay on campus, a GPU server
  running Ollama is the choice (one-time hardware cost).
- Switching between them is one line in `.env` (`MODEL_PROVIDER`), so the
  decision can change later without code changes.

## Other costs (not money)

- An administrator keeps documents current (upload new versions, delete old
  ones, check the Activity tab for unanswered questions): about 1–2 hours a
  month.
- Re-run the evaluation after model or prompt changes (15 minutes with
  Ollama, about 1 minute with Groq).
