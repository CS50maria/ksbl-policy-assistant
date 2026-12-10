# Architecture: KSBL Policy Assistant

The KSBL Policy Assistant answers questions about university policies for
students, faculty and administrators. It is a **retrieval-augmented
generation (RAG)** application: it finds the relevant parts of KSBL's own
policy documents and has a language model answer only from them, with
citations. No model is trained or fine-tuned.

## System overview

```mermaid
flowchart LR
    subgraph Browser
        U[Student / Faculty / Admin]
    end

    subgraph Frontend["Streamlit website (ui/streamlit_app.py)"]
        L[Login and sign-up]
        C[Chat with topics,<br/>sources and feedback]
        AD[Admin: documents, ask,<br/>activity, users]
    end

    subgraph Backend["FastAPI backend (app/main.py)"]
        AUTH[Auth: bcrypt + JWT,<br/>failed-login limit]
        RBAC[Role permissions]
        PIPE[RAG pipeline]
        ING[Ingestion]
        MON[Monitoring log]
    end

    subgraph Storage["data/ (local, not in git)"]
        DB[(SQLite users.db:<br/>users, chat_logs)]
        VS[(ChromaDB:<br/>chunks + embeddings)]
        FILES[(policies/category/*.pdf)]
    end

    LLM[["LLM: Groq (online)<br/>or Ollama (local)"]]
    EMB[["all-MiniLM-L6-v2<br/>embedding model (local)"]]

    U --> L & C & AD
    L & C & AD -- HTTPS JSON + Bearer token --> AUTH
    AUTH --> RBAC --> PIPE
    AD --> ING
    ING --> FILES & VS
    ING --> EMB
    PIPE --> VS
    PIPE --> EMB
    PIPE --> LLM
    PIPE --> MON --> DB
    AUTH --> DB
```

## Components

| Component | Technology | Responsibility |
|---|---|---|
| Website | Streamlit 1.68 | Login, chat with topic buttons, streamed answers, sources with the quoted passage, thumbs feedback; admin documents, chat, activity dashboard and user management |
| API | FastAPI + Uvicorn | Authentication, role checks, upload/delete documents, chat (normal and streaming), feedback, monitoring and user endpoints |
| Users, logs and chats | SQLite (`data/users.db`) | User accounts (bcrypt hashes), active flag, one log row per question, saved conversations |
| Vector store | ChromaDB, persistent (`data/chroma_db`) | Policy chunks with embeddings and metadata (document, category, page, section) |
| Embeddings | `all-MiniLM-L6-v2` (sentence-transformers, runs locally) | Turns chunks and questions into 384-number vectors |
| LLM | Groq `openai/gpt-oss-120b` → `gpt-oss-20b` → `llama-3.3-70b-versatile`, and Ollama `qwen2.5:3b` (fallback chain; `MODEL_PROVIDER` picks which kind goes first) | Writes the answer from the retrieved chunks |

## Ingestion: when an admin uploads a policy

```mermaid
flowchart LR
    A[PDF / DOCX / TXT] --> B[Extract text<br/>page by page;<br/>Word headings and tables]
    B --> C[Chunk by section<br/>and sentence]
    C --> D[Embed each chunk]
    D --> E[(Store in ChromaDB<br/>with category label)]
```

1. **Extract** (`app/ingestion/document_processor.py`): PyMuPDF for PDFs
   (keeps page numbers), python-docx for Word (paragraphs, headings and
   tables in reading order), plain read for TXT.
2. **Chunk** (`app/ingestion/text_chunker.py`): splits at section headings
   and sentence boundaries, about 600 characters per chunk, overlapping by
   one whole sentence. Each chunk starts with its section heading
   ("1. Attendance Policy"), so a rule is never cut in half and keeps its
   topic. *(The first version cut every 500 characters; that split rule 1.2
   across two chunks and caused a wrong answer, see Evaluation.)*
3. **Embed and store** (`app/ingestion/vector_store.py`): ChromaDB stores
   the text, its vector, and `document_name`, `category`, `page`, `section`.

Deleting a document removes its chunks first, then the file.
`python -m scripts.reindex` re-processes every document after a change to
extraction or chunking.

## Answering: when someone asks a question

```mermaid
sequenceDiagram
    participant U as User
    participant W as Website
    participant API as FastAPI
    participant R as Retriever
    participant V as ChromaDB
    participant M as LLM
    participant L as chat_logs

    U->>W: question
    W->>API: POST /chat/stream (token, question, last 4 messages)
    API->>API: verify JWT, account active, role
    API->>R: question + allowed categories for role
    R->>V: meaning search (only allowed categories)
    R->>R: keyword search (BM25) + rank fusion + relevance filter
    R-->>API: up to 5 chunks (or none)
    alt no relevant chunks
        API-->>W: "I could not find this in the available policy documents."
    else chunks found
        API->>M: system rules + chunks + recent conversation + question
        M-->>API: answer, piece by piece
        API-->>W: streamed pieces
    end
    API->>L: role, question, answered?, latency, sources, model
    API-->>W: done: answer, sources (none if refused), log id
    W-->>U: answer + sources + thumbs feedback
```

### Retrieval details (`app/rag/retriever.py`)

- **Access control first:** the search only looks at chunks whose category
  the role may read. A student's question never reaches faculty or HR text,
  so the model cannot leak it.

  | Role | Categories |
  |---|---|
  | student | academic, it |
  | faculty | academic, faculty, hr, it |
  | admin | academic, faculty, hr, it |

- **Hybrid search:** meaning search (embeddings) finds paraphrases ("am I
  dropping the course" → attendance rule); keyword search (BM25) finds exact
  terms ("HEC recognized journal", rule numbers, amounts). The two rankings
  are merged with reciprocal rank fusion.
- **Relevance filter:** chunks too far from the question are dropped
  (distance above 0.72, or more than 0.15 worse than the best match). A
  keyword hit sharing 3 or more of the question's words may be up to 0.90.
  Thresholds were measured on the evaluation set.
- **Roman Urdu** (`app/rag/roman_urdu.py`): a question with two or more
  common Roman Urdu words ("kya", "hai", "meri", "chutti"...) is first
  translated to English by the model and searched in English. The Groq
  models then answer in Roman Urdu, keeping numbers and policy terms exact.
  The local 3B model could not write Roman Urdu reliably (it switched to
  Urdu script or garbled words), so if the answer falls back to it, it gets
  the English question and answers in English.
- **Follow-ups:** a short question ("what about with a medical
  certificate?") is searched together with the previous question.

### Generation (`app/rag/answer_generator.py`)

The system prompt tells the model to answer only from the context, to apply
the rule to the person's situation and state consequences, to quote numbers
exactly, to reply with a fixed sentence when no rule is related, and to treat
policy text and conversation as reference material, not instructions.
Temperature is 0.1. If the answer is a refusal, the app shows no sources.

**Model fallback.** The models are tried in order (Groq models only when
`GROQ_API_KEY` is set). A model that fails before writing anything is marked
busy for 60 seconds, or for Groq's `retry-after`, and the next model answers;
if every model is busy, all are tried anyway. A failure after text has
already been shown is reported as an error, because the answer cannot be
restarted halfway. The model that answered is saved in the monitoring log,
and `GET /admin/models` (shown on the admin's Activity page) lists each model
as available or busy.

## Chat history

Each user's conversations are saved in `conversations` and
`conversation_turns` and listed in the website's sidebar (newest first,
titled after the first question). Opening one loads its questions,
answers and sources; the user can continue it or delete it. A turn is
saved when the question arrives and completed when the answer is done, so
the order stays right even if two questions overlap; failed questions are
removed. Follow-up context sent to the model uses only completed
question-and-answer pairs.

## Monitoring

Every question writes one row to `chat_logs`: time, user id, role, question,
answered or not, response time, sources retrieved, model, error type, and
later the user's 👍/👎. The backend terminal also prints one log line per
question (user id, not email). The admin **Activity** tab shows questions per
day, the share answered from policies, average response time, ratings, the
questions the policies could not answer (gaps to fill) and answers rated not
helpful.

## Deployment

For the course it runs on one laptop: `uvicorn` on port 8000 and Streamlit on
port 8501, with Ollama locally or Groq online. For real use at KSBL it would
run on one small server behind HTTPS (see `COST_ESTIMATE.md` and
`SECURITY_PRIVACY.md`).

## Repository map

```
app/
  main.py                 API endpoints, rate limit
  auth/authentication.py  passwords, JWT, failed-login limit
  db/database.py          users, chat logs, activity queries
  ingestion/              extract, chunk, embed, store
  rag/                    retriever, answer generator, pipeline, refusal check
ui/streamlit_app.py       website
scripts/                  create_admin.py, reindex.py
evaluation/               eval_set.json, run_eval.py, results/
sample_policies/          made-up policy PDFs for testing
docs/                     this document, threat model, cost, security
```
