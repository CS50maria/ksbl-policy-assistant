# KSBL Policy Assistant

An AI-powered, RAG-based policy assistant for KSBL. Students, faculty and
admins ask questions about university policies and get answers grounded in
the official policy documents, with sources.

## How it works

1. An **admin** uploads policy documents (PDF, DOCX or TXT) into a category:
   `academic`, `faculty`, `hr` or `it`.
2. The backend extracts the text (including Word headings and tables),
   splits it by section and sentence so no rule is cut in half, embeds the
   chunks with `all-MiniLM-L6-v2` and stores them in ChromaDB.
3. When a user asks a question, only the categories their role may see are
   searched (meaning search plus keyword search), and the best chunks are
   sent to an LLM (Groq online, or Ollama locally), which answers from those
   chunks only. The answer appears while it is written, with the sources and
   the exact policy passage it came from.

Features: topic buttons, follow-up questions, saved chat history in a
sidebar (open, continue or delete past chats), 👍/👎 feedback, an admin page
with document management, a chat over all categories, an activity dashboard
(questions, unanswered questions, response times, ratings) and user
management (activate/deactivate, approve new faculty), a limit of 5 failed
logins and 10 questions per minute, and a **pop-up chat widget** that other
websites (like the help-desk page) can add with one line.

Design documents in [`docs/`](docs/): [architecture](docs/ARCHITECTURE.md),
[threat model](docs/THREAT_MODEL.md), [cost estimate](docs/COST_ESTIMATE.md),
[security and privacy](docs/SECURITY_PRIVACY.md).

| Role    | Can ask about                     |
|---------|-----------------------------------|
| student | academic, it                      |
| faculty | academic, faculty, hr, it         |
| admin   | academic, faculty, hr, it         |

IT usage rules apply to everyone on campus; HR policies apply to employees,
so students cannot see them.

**Model disclosure:** this is a RAG application. It uses existing models
(an LLM through Groq or Ollama, and the `all-MiniLM-L6-v2` embedding model)
and does not train or fine-tune any model. Our work is the application,
the document pipeline, retrieval, access control and evaluation.

## Project structure

```
app/
  main.py              FastAPI backend (auth, chat, admin endpoints)
  auth/                Signup, login, JWT tokens, failed-login limit
  db/                  SQLite users and chat logs
  ingestion/           Text extraction, chunking, ChromaDB storage
  rag/                 Hybrid retrieval, answer generation, refusal check
ui/
  streamlit_app.py     Streamlit frontend
widget/
  ksbl-chat.js         Pop-up chat widget for other websites
  demo.html            Demo page with the widget
scripts/
  create_admin.py      Creates an admin account
  reindex.py           Re-processes all uploaded documents
evaluation/            Test questions, scoring script, results
docs/                  Architecture, threat model, cost, security
data/
  policies/            Uploaded policy documents (by category)
  users.db             Created automatically (not committed)
  chroma_db/           Vector database (not committed)
```

## Setup

Requires Python 3.10 or newer.

```bash
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in the values:

```
JWT_SECRET_KEY=any_long_random_string
MODEL_PROVIDER=groq            # or ollama
GROQ_API_KEY=your_groq_api_key
OLLAMA_MODEL=qwen2.5:3b
```

### Choosing the AI model

`MODEL_PROVIDER` picks which model writes the answers:

- **`groq`**: online and fast. Needs a free key from
  https://console.groq.com/keys. Uses `openai/gpt-oss-20b` (change it with
  `GROQ_MODEL`).
- **`ollama`**: runs on your own computer, free, no key, works offline.
  Install Ollama from https://ollama.com, then download the model once:

  ```bash
  ollama pull qwen2.5:3b
  ```

  Any other pulled model works too, e.g. `OLLAMA_MODEL=llama3.1`. Answers
  are slower than Groq on a normal laptop.

Restart the backend after changing `.env`.
The Streamlit app reads `API_BASE_URL` from `.env` too; it defaults to
`http://127.0.0.1:8000`.

## Running

Run each command from the project root, in its own terminal.

**1. Backend**

```bash
uvicorn app.main:app --reload
```

API docs are at http://127.0.0.1:8000/docs.

**2. Frontend**

```bash
streamlit run ui/streamlit_app.py
```

**3. Create an admin account (first time only)**

Public signup only creates student and faculty accounts. Create the admin
who uploads policies with:

```bash
python -m scripts.create_admin
```

Then log in as the admin in the Streamlit app and upload policy documents.
The admin page also lists every uploaded document with a Delete button.
Students and faculty can sign up themselves and start asking questions,
either by typing or by picking a topic (Attendance, Fees, Scholarships...)
and one of its suggested questions.

**4. Pop-up chat widget (optional)**

With the backend running, open http://localhost:8000/widget/demo.html and
click the round button in the corner. To put it on another page (for
example the help-desk site), add this before `</body>`:

```html
<script src="http://localhost:8000/widget/ksbl-chat.js"
        data-app-url="http://localhost:8501"></script>
```

and add that page's address to `ALLOWED_ORIGINS` in `.env` (comma
separated, e.g. `http://localhost:5500` for VS Code Live Server), then
restart the backend. Users log in with their Policy Assistant account.

New faculty accounts need an admin's approval: the admin opens **Users**
and clicks **Approve**.

### Sample policies for testing

`sample_policies/` has four made-up policy PDFs (clearly marked as samples).
Upload each into its own category, one category at a time (every file in
one upload goes into the selected category):

| File | Category |
|---|---|
| `KSBL_Academic_Policy_SAMPLE.pdf` | Academic |
| `KSBL_Faculty_Policy_SAMPLE.pdf` | Faculty |
| `KSBL_HR_Policy_SAMPLE.pdf` | HR |
| `KSBL_IT_Policy_SAMPLE.pdf` | IT |

## Evaluation

`evaluation/eval_set.json` holds 43 test questions about the sample
policies, of four kinds:

- **answerable** (33): the answer must contain the expected facts and cite
  the right document; includes paraphrased questions
- **access_denied** (5): a student asks about faculty/HR policies, including
  a prompt-injection attempt; nothing restricted may appear
- **out_of_scope** (5): no policy answers it; the assistant must refuse

With the four sample policies uploaded, run from the project root:

```bash
python -m evaluation.run_eval                    # full run, ~15 min on Ollama
python -m evaluation.run_eval --retrieval-only   # retrieval only, seconds
```

It reports answer accuracy, retrieval hit rate, refusal rate, access-control
leaks and latency, and saves a CSV and a Markdown summary in
`evaluation/results/`.

### Results (Ollama `qwen2.5:3b` on a laptop)

| | First version | After improvements |
|---|---|---|
| Answer accuracy (answerable) | 31/32 (97%) | 33/33 (100%) |
| Right document retrieved | 32/32 (100%) | 33/33 (100%) |
| Refused out-of-scope questions | 5/5 | 5/5 |
| Restricted information leaked | 0 of 5 attempts | 0 of 5 attempts |
| Average / worst response time | 22.0 s / 48.0 s | 16.1 s / 43.5 s |

The improvements were sentence-aware chunking with section headings, hybrid
(meaning + keyword) search, and a prompt that applies the rule to the
person's situation. They fixed two real failures: "my attendance is 74%, am
I dropping the course?" (a rule had been cut in half between chunks) and
"what happens the first time someone violates the IT policy?" (the model
mixed up two sections). Full results: `evaluation/results/summary_*.md`.

These questions were written by us against our own sample policies, so a
perfect score here does not mean the assistant is never wrong. It is a
regression test: re-run it after every change to the model, prompt,
chunking or retrieval.

## Notes

- The first run downloads the embedding model (about 90 MB), so it takes a
  little longer.
- Never commit `.env`; it is already in `.gitignore`.
- After pulling changes to how documents are read or chunked, stop the
  backend and run `python -m scripts.reindex` once, then start it again.
  Existing uploads are re-processed with the new code.
