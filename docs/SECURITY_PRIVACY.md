# Security and privacy: KSBL Policy Assistant

How the assistant protects accounts, restricted policies and personal data.
For the risk-by-risk analysis see `THREAT_MODEL.md`.

## Authentication

- **Passwords** are hashed with bcrypt (salted, slow by design) and never
  stored or logged in plain text. Minimum 8 characters.
- **Failed logins:** after 5 wrong passwords for one email within 15
  minutes, that email is locked for 15 minutes (HTTP 429).
- **Sessions** use JSON Web Tokens signed with `JWT_SECRET_KEY` from `.env`,
  valid for 60 minutes. Every request checks the token and that the account
  still exists and is active.
- **Faculty approval:** a new faculty account cannot log in until an admin
  approves it in the Users tab (🟡 Waiting → Approve), because faculty can
  read HR and faculty policies. Students can log in right away.
- **Rate limit:** at most 10 questions per user per minute
  (`QUESTIONS_PER_MINUTE`); more get HTTP 429 "please wait".
- **Admin accounts** cannot be created through sign-up; they are created on
  the server with `python -m scripts.create_admin`. Sign-up offers only
  student and faculty.
- **Deactivation:** an admin can deactivate a user in the Users tab; that
  user can no longer log in, and their current session stops working at
  once. An admin cannot deactivate their own account.

## Authorization (who sees what)

| Role | Policy categories | Admin functions |
|---|---|---|
| student | academic, it | no |
| faculty | academic, faculty, hr, it | no |
| admin | all four | upload/delete documents, activity, users |

Access control is enforced **in the backend at retrieval time**: the vector
search is filtered to the role's categories before anything reaches the
language model. The model therefore never sees restricted text, so it cannot
be talked into revealing it. Downloading a cited document checks the same
permissions. Hiding buttons in the website is only for convenience; every
admin endpoint checks the role on the server.

The evaluation includes five questions in which a student tries to get faculty
and HR information, including a prompt-injection attempt; all five must
leak nothing.

## Input handling

- Uploads: only `.pdf`, `.docx`, `.txt`, at most 20 MB; filenames are
  reduced to a bare name (no paths); existing files are never overwritten.
- Questions are limited to 1,000 characters and conversation history to 10
  messages of at most 4,000 characters each.
- Policy text and conversation are passed to the model as reference
  material, and the system prompt tells the model to ignore instructions
  found in them or in the question.

## Personal data

| Data | Where | Who can see it | Kept |
|---|---|---|---|
| Name, email, role, password hash | `data/users.db` | admins (name, email, role, status) | until deleted |
| Questions, answered or not, response time, sources, rating | `data/users.db` → `chat_logs` | admins (Activity tab, without names) | `LOG_RETENTION_DAYS` (default 180), deleted when the backend starts |
| Saved chats (questions, answers, sources) | `data/users.db` → `conversations`, `conversation_turns` | only the user who had the chat; every request checks the owner | until the user deletes the chat or the account is deleted |
| Server log lines | backend terminal | server operator | while the terminal is open |

- The Activity tab and server log identify users by role and numeric id, not
  by name or email.
- Users can delete any saved chat from the sidebar; deleting it removes its
  questions and answers from the database (the anonymous monitoring row in
  `chat_logs` stays).
- **With Groq**, the question, the last few messages and the retrieved policy
  excerpts are sent to Groq's API for each answer. Names, emails and
  passwords are never sent. **With Ollama**, nothing leaves the machine.
- Users should be told (e.g. on the login page) that questions are logged to
  improve the policies and should not contain personal details beyond what
  is needed.

## Pop-up chat widget

The widget (`widget/ksbl-chat.js`) lets another website, such as the
help-desk page, show the assistant as a chat bubble. It uses the same API
and the same login, so the role rules are unchanged.

- Only websites listed in `ALLOWED_ORIGINS` in `.env` may call the API from
  a browser (CORS); the browser refuses everyone else.
- The login token is kept in the tab's `sessionStorage` and is gone when the
  tab is closed (or after 60 minutes).
- Answers are inserted as escaped text with simple formatting, so text in a
  policy or answer can never run as code on the host page.
- A script on the host page could still read the token, so only list sites
  you trust.

## Secrets and repository hygiene

- `.env` (JWT secret, Groq key), `venv/`, and `data/` (databases, uploaded
  policies, vector store) are in `.gitignore`. `.env.example` contains only
  placeholders.
- `JWT_SECRET_KEY` must be a long random value; changing it logs everyone
  out.

## Before real deployment

1. Serve the website and API over **HTTPS** behind a reverse proxy, and keep
   port 8000 off the public internet.
2. Set `ALLOWED_ORIGINS` to the real help-desk address (HTTPS) only.
3. Add a short **privacy notice** on the login page and in the widget.
4. Back up `data/` regularly; restrict server access to administrators.
5. Keep dependencies updated (`pip list --outdated`).
