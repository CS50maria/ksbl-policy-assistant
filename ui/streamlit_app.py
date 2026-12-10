
import html
import json
import os

import pandas as pd
import requests
import streamlit as st
from streamlit.runtime.scriptrunner_utils.exceptions import ScriptControlException

from pathlib import Path
from urllib.parse import quote
from dotenv import load_dotenv


# ---------------- CONFIGURATION ----------------

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR.parent / ".env")

API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

LOGO_PATH = BASE_DIR / "assets" / "ksbl_logo.png"
AVATAR_PATH = BASE_DIR / "assets" / "ksbl_avatar.png"


# ---------------- PAGE CONFIG ----------------

st.set_page_config(
    page_title="KSBL Policy Assistant",
    page_icon="🎓",
    layout="wide",
    # The sidebar holds the chat history once someone is logged in
    initial_sidebar_state=(
        "expanded" if st.session_state.get("access_token") else "collapsed"
    )
)


# ---------------- SESSION STATE ----------------

defaults = {
    "auth_mode": "Login",
    "access_token": None,
    "user": None,
    "signup_message": None,
    "messages": [],
    "pending_question": None,
    "uploader_key": 0,
    "admin_messages": [],
    "document_cache": {},
    "conversation_id": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ---------------- API ERROR HANDLING ----------------

def get_error_message(response):

    try:
        error = response.json().get(
            "detail", "Request failed."
        )

        if isinstance(error, list):
            return "; ".join(
                str(item.get("msg", item))
                for item in error
            )

        return str(error)

    except (ValueError, AttributeError):
        return "Something went wrong. Please try again."


# ---------------- LOGOUT ----------------

def logout():

    st.session_state.access_token = None
    st.session_state.user = None
    st.session_state.auth_mode = "Login"
    st.session_state.messages = []
    st.session_state.pending_question = None
    st.session_state.admin_messages = []
    st.session_state.document_cache = {}
    st.session_state.conversation_id = None

    # Widgets own these keys; they may be removed but not reassigned
    for key in ("selected_topic", "admin_section", "activity_days"):
        st.session_state.pop(key, None)

    st.rerun()


# ---------------- CHAT TOPICS ----------------
# Topic buttons on the chat page, like a campus helpdesk. Picking a topic
# shows ready-made questions for it; users can still type anything.

STUDENT_TOPICS = {
    "📅 Attendance": [
        "What is the attendance policy?",
        "What happens if my attendance is below 80%?",
        "How do I get a medical absence excused?"
    ],
    "🎓 Grades & GPA": [
        "How are my grades calculated?",
        "What is the grading scale?",
        "What GPA puts me on probation?",
        "How do I request a grade review?"
    ],
    "📝 Exams": [
        "What are the examination rules?",
        "What if I miss an exam?",
        "What happens if someone cheats in an exam?"
    ],
    "🏖️ Leave & Breaks": [
        "Can I take a semester off?",
        "What happens if I don't register for a semester?"
    ],
    "💰 Fees": [
        "How much does a make-up exam cost?",
        "Is there a fee for a grade review?",
        "Do I pay fees during a semester break?"
    ],
    "🎖️ Scholarships": [
        "What scholarships does KSBL offer?",
        "How do I apply for a scholarship?",
        "What GPA do I need to keep my scholarship?"
    ],
    "💻 IT & Wi-Fi": [
        "How many devices can I connect to the campus Wi-Fi?",
        "What are the password rules?",
        "How many free pages can I print?",
        "My account is locked. What do I do?"
    ]
}

FACULTY_TOPICS = {
    "📚 Teaching Load": [
        "How many courses do full-time faculty teach?",
        "How many office hours must I hold?",
        "What if I have to miss a class?"
    ],
    "📝 Exams & Grading": [
        "When must I submit final exam papers?",
        "When must final grades be entered?",
        "How do I change a grade after submission?"
    ],
    "🏖️ Leave": [
        "How much annual leave do I get?",
        "Can I carry forward unused leave?",
        "What is the maternity and paternity leave policy?"
    ],
    "🔬 Research": [
        "How much is the faculty research grant?",
        "When are research grant applications reviewed?",
        "Is there a bonus for publishing a paper?"
    ],
    "🎤 Development": [
        "How much can I claim for conferences or training?"
    ],
    "👥 HR": [
        "How long is the probation period for new employees?",
        "What does the medical insurance cover?",
        "When are performance appraisals held?",
        "What is the notice period for resignation?"
    ],
    "💻 IT & Wi-Fi": [
        "How many devices can I connect to the campus Wi-Fi?",
        "What are the password rules?",
        "What happens if someone breaks the IT policy?"
    ],
    "🎓 Student Policies": [
        "What is the student attendance policy?",
        "How are student grades calculated?"
    ]
}

# The admin can ask about every category, e.g. to check a new upload
ADMIN_TOPICS = {
    "🎓 Academic": STUDENT_TOPICS["📅 Attendance"] + STUDENT_TOPICS["🎖️ Scholarships"][:1],
    "📚 Faculty": FACULTY_TOPICS["📚 Teaching Load"] + FACULTY_TOPICS["🔬 Research"][:1],
    "👥 HR": FACULTY_TOPICS["👥 HR"],
    "💻 IT": FACULTY_TOPICS["💻 IT & Wi-Fi"]
}


# ---------------- CHAT API ----------------

# How many earlier messages go with each question (for follow-ups)
HISTORY_TO_SEND = 4


# ---------------- PRIVACY NOTICE ----------------

def show_privacy_notice():
    """Short note under the login and sign-up forms, with the details."""

    online = bool(os.getenv("GROQ_API_KEY", "").strip())
    days = os.getenv("LOG_RETENTION_DAYS", "180")

    model_line = (
        "To write an answer, your question, the last few messages of the chat "
        "and the matching policy text are sent to **Groq**, an online AI "
        "service. If Groq is unavailable, a model on the KSBL server answers "
        "instead." if online else
        "Answers are written by an AI model running on the KSBL server; your "
        "questions are not sent to an outside service."
    )

    st.caption(
        "🔒 Your questions are saved to show your chat history and to improve "
        "the answers" + (", and are sent to an online AI service to write replies."
                         if online else ".")
    )

    with st.expander("Privacy details"):
        st.markdown(f"""
**What is stored**
- **Your account:** name, email and role. Your password is stored only as a
  secure hash, never as plain text.
- **Your chats:** questions, answers and sources, so you can reopen them.
  Only you can see them, and you can delete any chat from the sidebar.
- **Usage log:** each question, whether it was answered, the response time
  and your 👍/👎 rating. Administrators see it **without your name or
  email**, to find gaps in the policies. It is deleted after **{days} days**.

**Where your questions go**
- {model_line}

**Please don't** type passwords, CNIC numbers, medical details or other
private information into your questions.
""")


def auth_header():
    return {"Authorization": f"Bearer {st.session_state.access_token}"}


def recent_history(history, before):
    """The last few completed question-and-answer pairs before the given
    message. A question still waiting for its answer, or one that failed,
    is left out: an unanswered question confuses the model."""

    earlier = []
    items = []

    for item in history:
        if item is before:
            break
        items.append(item)

    for index, item in enumerate(items[:-1]):

        reply = items[index + 1]

        if (item["role"] == "user" and reply["role"] == "assistant"
                and not reply.get("error")):
            earlier.append({"role": "user", "content": item["content"]})
            earlier.append({"role": "assistant", "content": reply["content"]})

    return earlier[-HISTORY_TO_SEND:]


def stream_chat_message(question, history, conversation_id, outcome):
    """
    Ask the backend and yield the answer text piece by piece.
    When it finishes, outcome holds {"result": {...}} or {"error": "..."}.
    """

    try:

        with requests.post(
            f"{API_BASE_URL}/chat/stream",
            headers=auth_header(),
            json={
                "question": question,
                "history": history,
                "conversation_id": conversation_id
            },
            stream=True,
            timeout=(10, 240)
        ) as response:

            if response.status_code == 401:
                outcome["expired"] = True
                outcome["error"] = "Your session has expired. Please log in again."
                return

            if response.status_code != 200:
                outcome["error"] = get_error_message(response)
                return

            for line in response.iter_lines(decode_unicode=True):

                if not line:
                    continue

                event = json.loads(line)

                if event["type"] == "token":
                    yield event["text"]
                elif event["type"] == "done":
                    outcome["result"] = event
                else:
                    outcome["error"] = event.get(
                        "detail", "Unable to process your question."
                    )

    except requests.exceptions.Timeout:
        outcome["error"] = "The AI response took too long. Please try again."

    except requests.exceptions.ConnectionError:
        outcome["error"] = "Cannot connect to the backend server."

    except (requests.exceptions.RequestException, ValueError, KeyError):
        outcome["error"] = "Unable to process your question. Please try again."

    if "result" not in outcome and "error" not in outcome:
        outcome["error"] = "The answer was interrupted. Please try again."


def send_feedback(log_id, widget_key):
    """Called when a thumbs button is clicked."""

    value = st.session_state.get(widget_key)

    if value is None:
        return

    try:
        requests.post(
            f"{API_BASE_URL}/chat/feedback",
            headers=auth_header(),
            json={"log_id": log_id, "rating": 1 if value == 1 else -1},
            timeout=10
        )
    except requests.exceptions.RequestException:
        pass  # feedback is optional; never interrupt the chat for it


def fetch_document(category, document_name):
    """Download a cited policy file (role-checked by the backend)."""

    cache = st.session_state.document_cache
    key = f"{category}/{document_name}"

    if key not in cache:
        try:
            response = requests.get(
                f"{API_BASE_URL}/documents/{category}/{quote(document_name)}",
                headers=auth_header(),
                timeout=30
            )
            cache[key] = response.content if response.status_code == 200 else None
        except requests.exceptions.RequestException:
            cache[key] = None

    return cache[key]


# ---------------- DISPLAY CHAT HISTORY ----------------

def avatar_for(role):

    if role == "assistant":
        return str(AVATAR_PATH) if AVATAR_PATH.exists() else ":material/school:"

    return ":material/person:"


def render_sources(sources, message_index):

    st.markdown("**Sources**")

    for number, source in enumerate(sources):

        document = source.get("document_name", "Unknown document")
        category = source.get("category", "")
        page = source.get("page")

        label = f"📄 {document}"
        if page is not None:
            label += f" — page {page}"
        if source.get("section"):
            label += f" · {source['section']}"

        with st.expander(label):

            if source.get("passage"):
                st.caption("The policy text this answer is based on:")
                passage = html.escape(source["passage"]).replace("\n", "<br>")
                st.markdown(
                    f'<div class="policy-passage">{passage}</div>',
                    unsafe_allow_html=True
                )

            button_key = f"open_{message_index}_{number}"
            cache_key = f"{category}/{document}"

            if cache_key in st.session_state.document_cache:

                data = st.session_state.document_cache[cache_key]

                if data:
                    st.download_button(
                        f"Download {document}",
                        data=data,
                        file_name=document,
                        key=f"download_{message_index}_{number}"
                    )
                else:
                    st.caption("This document is no longer available.")

            elif st.button("Get the full document", key=button_key):
                fetch_document(category, document)
                st.rerun()


def render_message(message, index):

    if message.get("error"):
        st.error(message["content"])
        return

    st.markdown(message["content"])

    if message.get("sources"):
        render_sources(message["sources"], index)

    if message["role"] == "assistant" and message.get("log_id"):

        widget_key = f"feedback_{message['log_id']}"

        # A saved chat shows the rating given earlier (1 = up, -1 = down;
        # st.feedback counts thumbs as 1 = up, 0 = down)
        saved = {1: 1, -1: 0}.get(message.get("feedback"))

        st.feedback(
            "thumbs",
            key=widget_key,
            default=saved,
            on_change=send_feedback,
            args=(message["log_id"], widget_key)
        )


def display_messages():

    for index, message in enumerate(st.session_state.messages):

        with st.chat_message(message["role"], avatar=avatar_for(message["role"])):
            render_message(message, index)


# ---------------- PROCESS USER QUESTION ----------------

def process_question(question):

    if not question or not question.strip():
        return

    question = question.strip()

    # Keep a direct reference to the chat history. If the user sends another
    # question while this one is loading, Streamlit starts a new run of the
    # page and stops this one the next time it touches st.session_state.
    # Saving the reply through this reference still works, so it isn't lost.
    history = st.session_state.messages

    user_message = {
        "role": "user",
        "content": question
    }

    history.append(user_message)

    with st.chat_message("user", avatar=avatar_for("user")):
        st.markdown(question)

    # The first question of a new chat starts a saved conversation, titled
    # after the question. This happens before the answer is requested, so
    # a second question sent meanwhile goes into the same conversation.
    if st.session_state.conversation_id is None:
        st.session_state.conversation_id = create_conversation(question)

    conversation_id = st.session_state.conversation_id

    outcome = {}
    earlier = recent_history(history, user_message)
    visible = True

    with st.chat_message("assistant", avatar=avatar_for("assistant")):

        placeholder = st.empty()
        placeholder.caption("Searching the policies...")
        text = ""

        # Show the answer while it is being written. If the user sends
        # another question meanwhile, Streamlit stops this run at the next
        # screen update. Then keep reading the answer without showing it,
        # so it can still be saved; the newer run will display it.
        for piece in stream_chat_message(question, earlier, conversation_id, outcome):

            text += piece

            if visible:
                try:
                    placeholder.markdown(text + " ▌")
                except ScriptControlException:
                    visible = False

    if "result" in outcome:
        result = outcome["result"]
        message = {
            "role": "assistant",
            "content": result.get("answer") or "No answer was returned.",
            "sources": result.get("sources", []),
            "log_id": result.get("log_id")
        }
    else:
        message = {
            "role": "assistant",
            "content": outcome["error"],
            "error": True
        }

    # Put the reply right after its own question
    position = next(
        i for i, item in enumerate(history) if item is user_message
    )
    history.insert(position + 1, message)

    if not visible:
        return  # a newer run owns the screen now

    if outcome.get("expired"):
        logout()

    # Redraw with sources and feedback buttons, and show answers to earlier
    # questions that arrived meanwhile
    st.rerun()


# ---------------- PAGE HEADER ----------------

def show_header(subtitle):

    user = st.session_state.user

    with st.container(key="app_header"):

        logo, title, account = st.columns([1, 7, 2], vertical_alignment="center")

        if AVATAR_PATH.exists():
            logo.image(str(AVATAR_PATH), width=56)

        title.markdown(
            f'<div class="header-title">KSBL Policy Assistant</div>'
            f'<div class="header-subtitle">{html.escape(subtitle)}</div>',
            unsafe_allow_html=True
        )

        with account:
            st.markdown(
                f'<div class="header-user">{html.escape(user.get("name", ""))}'
                f'<br><span>{html.escape(user.get("role", "").capitalize())}</span></div>',
                unsafe_allow_html=True
            )
            if st.button("Logout", key="header_logout"):
                logout()


# ---------------- CHAT HISTORY ----------------
# Conversations are saved by the backend, per user. The sidebar lists them;
# clicking one loads it, so the user can read it again and keep asking.

def create_conversation(question):
    """Start a saved conversation. Returns its id, or None if saving fails
    (the chat still works, it just isn't saved)."""

    try:
        response = requests.post(
            f"{API_BASE_URL}/conversations",
            headers=auth_header(),
            json={"title": question[:80]},
            timeout=10
        )
        return response.json()["id"] if response.status_code == 200 else None
    except (requests.exceptions.RequestException, ValueError, KeyError):
        return None


def load_conversations():

    try:
        response = requests.get(
            f"{API_BASE_URL}/conversations",
            headers=auth_header(),
            timeout=10
        )
        return response.json()["conversations"] if response.status_code == 200 else []
    except (requests.exceptions.RequestException, ValueError, KeyError):
        return []


def start_new_chat():
    st.session_state.messages = []
    st.session_state.conversation_id = None
    st.session_state.pending_question = None


def open_conversation(conversation_id):

    try:
        response = requests.get(
            f"{API_BASE_URL}/conversations/{conversation_id}",
            headers=auth_header(),
            timeout=10
        )
        turns = response.json()["turns"] if response.status_code == 200 else None
    except (requests.exceptions.RequestException, ValueError, KeyError):
        turns = None

    if turns is None:
        st.toast("Could not open that chat.", icon=":material/error:")
        return

    messages = []

    for turn in turns:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({
            "role": "assistant",
            "content": turn["answer"],
            "sources": turn["sources"],
            "log_id": turn["log_id"],
            "feedback": turn.get("feedback")
        })

    st.session_state.messages = messages
    st.session_state.conversation_id = conversation_id
    st.session_state.pending_question = None


def remove_conversation(conversation_id):

    try:
        requests.delete(
            f"{API_BASE_URL}/conversations/{conversation_id}",
            headers=auth_header(),
            timeout=10
        )
    except requests.exceptions.RequestException:
        st.toast("Could not delete that chat.", icon=":material/error:")
        return

    if st.session_state.conversation_id == conversation_id:
        start_new_chat()


def show_history_sidebar():

    with st.sidebar:

        st.markdown("### Your chats")

        st.button(
            "New chat",
            key="new_chat",
            icon=":material/add:",
            on_click=start_new_chat
        )

        conversations = load_conversations()

        if not conversations:
            st.caption("Your conversations will appear here.")
            return

        for conversation in conversations:

            current = conversation["id"] == st.session_state.conversation_id
            title = conversation["title"]
            if len(title) > 42:
                title = title[:40].rstrip() + "…"

            open_column, delete_column = st.columns(
                [6, 1], gap="small", vertical_alignment="center"
            )

            open_column.button(
                title,
                key=f"conversation_{conversation['id']}",
                type="primary" if current else "secondary",
                help=conversation["title"],
                on_click=open_conversation,
                args=(conversation["id"],)
            )

            delete_column.button(
                "",
                key=f"delete_conversation_{conversation['id']}",
                icon=":material/delete:",
                type="tertiary",
                help="Delete this chat",
                on_click=remove_conversation,
                args=(conversation["id"],)
            )


# ---------------- CHAT AREA (SHARED) ----------------

def ask_suggestion(question):
    """A suggested question was clicked. The new question and its answer
    appear at the bottom of the conversation, so close the suggestion list
    (the conversation moves up) and confirm the click straight away."""

    st.session_state.pending_question = question
    st.session_state.pop("selected_topic", None)
    st.toast(f"Asking: {question}", icon=":material/forum:")


def show_chat(topics, placeholder):

    st.subheader("How can I help you today?")

    st.write("Pick a topic, or type your own question below. "
             "You can ask follow-up questions too.")

    # A topic from another role's list can't be selected here
    if st.session_state.get("selected_topic") not in topics:
        st.session_state.pop("selected_topic", None)

    topic = st.pills(
        "Topics",
        list(topics.keys()),
        key="selected_topic",
        label_visibility="collapsed"
    )

    if topic:

        col1, col2 = st.columns(2)

        for index, suggested in enumerate(topics[topic]):

            column = col1 if index % 2 == 0 else col2

            column.button(
                suggested,
                key=f"suggest_{topic}_{index}",
                on_click=ask_suggestion,
                args=(suggested,)
            )

    st.divider()

    show_history_sidebar()

    # Display previous conversation
    display_messages()

    # Chat input
    question = st.chat_input(placeholder)

    # Handle suggested questions
    if st.session_state.pending_question:

        question = st.session_state.pending_question

        st.session_state.pending_question = None

    if question:
        process_question(question)


# ---------------- STUDENT / FACULTY CHAT ----------------

def show_chat_page(role):

    name = st.session_state.user.get("name", "")

    if role == "student":
        show_header("Your university policy information assistant")
        st.markdown(f"### Welcome, {html.escape(name)}!")
        show_chat(STUDENT_TOPICS, "Ask anything about KSBL policies...")
    else:
        show_header("Your faculty policy information assistant")
        st.markdown(f"### Welcome, {html.escape(name)}!")
        show_chat(FACULTY_TOPICS, "Ask anything about faculty, HR or IT policies...")


# ---------------- ADMIN: DOCUMENTS ----------------

def show_admin_documents():

    st.subheader("Policy Document Management")

    st.write(
        "Upload KSBL policy documents to make them available "
        "to the AI Policy Assistant."
    )

    category = st.selectbox(
        "Select Policy Category",
        ["academic", "faculty", "hr", "it"],
        format_func=lambda value: value.upper() if value in ("hr", "it") else value.capitalize()
    )

    # Changing this key gives a fresh, empty file uploader after each upload
    uploaded_files = st.file_uploader(
        "Choose policy documents",
        type=["pdf", "docx", "txt"],
        accept_multiple_files=True,
        key=f"policy_uploader_{st.session_state.uploader_key}"
    )

    if uploaded_files:
        st.caption(
            f"All {len(uploaded_files)} selected file(s) will be added to "
            f"the **{category.capitalize()}** category."
        )

    if st.button(
        f"Upload to {category.capitalize()}",
        disabled=not uploaded_files
    ):

        results = []

        for uploaded_file in uploaded_files:

            try:

                with st.spinner(
                    f"Processing {uploaded_file.name}..."
                ):

                    response = requests.post(
                        f"{API_BASE_URL}/admin/upload-policy",
                        headers=auth_header(),
                        data={
                            "category": category
                        },
                        files={
                            "file": (
                                uploaded_file.name,
                                uploaded_file.getvalue(),
                                uploaded_file.type
                            )
                        },
                        timeout=180
                    )

                if response.status_code == 200:

                    result = response.json()

                    results.append((
                        "success",
                        f"{result['document_name']} added to "
                        f"{category.capitalize()} "
                        f"({result['total_chunks']} chunks created)."
                    ))

                else:

                    results.append((
                        "error",
                        f"{uploaded_file.name}: "
                        f"{get_error_message(response)}"
                    ))

            except requests.exceptions.Timeout:

                results.append((
                    "error",
                    f"{uploaded_file.name}: Processing took too long."
                ))

            except requests.exceptions.RequestException:

                results.append((
                    "error",
                    f"{uploaded_file.name}: Unable to connect to the backend."
                ))

        # Keep the results, clear the file uploader and refresh the list
        st.session_state.admin_messages = results
        st.session_state.uploader_key += 1
        st.rerun()

    for kind, text in st.session_state.admin_messages:

        if kind == "success":
            st.success(text)
        else:
            st.error(text)

    st.divider()

    st.subheader("Uploaded Documents")

    try:

        response = requests.get(
            f"{API_BASE_URL}/admin/policies",
            headers=auth_header(),
            timeout=10
        )

        documents = (
            response.json().get("documents", [])
            if response.status_code == 200 else None
        )

    except (requests.exceptions.RequestException, ValueError):

        documents = None

    if documents is None:

        st.error("Unable to load the document list.")

    elif not documents:

        st.info("No policy documents have been uploaded yet.")

    else:

        for document in documents:

            name = document["document_name"]
            doc_category = document["category"]

            col1, col2, col3 = st.columns([6, 2, 1.2])

            col1.write(f"📄 {name}")
            col2.write(doc_category.capitalize())

            if col3.button(
                "Delete",
                key=f"delete_{doc_category}_{name}"
            ):

                try:

                    response = requests.delete(
                        f"{API_BASE_URL}/admin/policies/"
                        f"{doc_category}/{quote(name)}",
                        headers=auth_header(),
                        timeout=30
                    )

                    if response.status_code == 200:
                        st.session_state.admin_messages = [
                            ("success", response.json()["message"])
                        ]
                    else:
                        st.session_state.admin_messages = [
                            ("error", get_error_message(response))
                        ]

                except requests.exceptions.RequestException:

                    st.session_state.admin_messages = [
                        ("error", "Unable to connect to the backend.")
                    ]

                st.rerun()


# ---------------- ADMIN: ACTIVITY (MONITORING) ----------------

def show_model_status():
    """The AI models in the order they are tried, and which are busy."""

    try:
        response = requests.get(
            f"{API_BASE_URL}/admin/models", headers=auth_header(), timeout=10
        )
        data = response.json() if response.status_code == 200 else None
    except (requests.exceptions.RequestException, ValueError):
        data = None

    if not data:
        return

    with st.container(border=True):
        st.markdown("**AI models** · tried in this order; a busy one is skipped")

        chips = []
        for m in data["models"]:
            provider = "Groq" if m["provider"] == "groq" else "Local (Ollama)"
            label = f"{provider}: {m['model']}"
            if m["available"]:
                chips.append(f":green-badge[{label} · available]")
            else:
                chips.append(f":orange-badge[{label} · busy, retry in {m['retry_in']}s]")

        st.markdown(" ".join(chips))

        if not data["groq_key"]:
            st.caption("Only the local model is in use. Add GROQ_API_KEY to "
                       "`.env` and restart the backend to add the Groq models.")


def show_admin_activity():

    st.subheader("Activity")

    show_model_status()

    days = st.segmented_control(
        "Period", [7, 30, 90], default=30, key="activity_days",
        format_func=lambda d: f"Last {d} days"
    ) or 30

    try:
        response = requests.get(
            f"{API_BASE_URL}/admin/activity",
            headers=auth_header(),
            params={"days": days},
            timeout=10
        )
        data = response.json() if response.status_code == 200 else None
    except (requests.exceptions.RequestException, ValueError):
        data = None

    if data is None:
        st.error("Unable to load activity.")
        return

    totals = data["totals"]
    questions = totals["questions"]

    if not questions:
        st.info("No questions have been asked in this period yet.")
        return

    rated = totals["helpful"] + totals["not_helpful"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Questions", questions)
    c2.metric("Answered from policies", f"{100 * totals['answered'] / questions:.0f}%")
    c3.metric("Average response time", f"{totals['avg_latency_ms'] / 1000:.1f} s")
    c4.metric(
        "Rated helpful",
        f"{100 * totals['helpful'] / rated:.0f}%" if rated else "No ratings",
        help=f"{totals['helpful']} 👍 and {totals['not_helpful']} 👎"
    )

    if totals["errors"]:
        st.warning(f"{totals['errors']} question(s) failed with an error. "
                   "Check the backend terminal for details.")

    if data["per_day"]:
        st.markdown("**Questions per day**")
        chart = pd.DataFrame(data["per_day"]).set_index("day")
        chart["not answered"] = chart["questions"] - chart["answered"]
        st.bar_chart(chart[["answered", "not answered"]], color=["#214d9b", "#f5a623"])

    left, right = st.columns(2)

    with left:
        st.markdown("**Questions the policies didn't answer**")
        st.caption("Gaps to fill: add or update a policy document.")
        if data["unanswered"]:
            st.dataframe(
                pd.DataFrame(data["unanswered"])[["question", "role", "created_at"]],
                hide_index=True, width="stretch"
            )
        else:
            st.caption("None. 🎉")

    with right:
        st.markdown("**Answers rated not helpful**")
        st.caption("Worth checking against the policy.")
        if data["not_helpful"]:
            st.dataframe(
                pd.DataFrame(data["not_helpful"])[["question", "role", "created_at"]],
                hide_index=True, width="stretch"
            )
        else:
            st.caption("None.")

    with st.expander("Recent questions"):
        recent = pd.DataFrame(data["recent"])
        recent["answered"] = recent["answered"].map({1: "yes", 0: "no"})
        recent["feedback"] = recent["feedback"].map({1: "👍", -1: "👎"}).fillna("")
        recent["seconds"] = (recent["latency_ms"] / 1000).round(1)
        st.dataframe(
            recent[["created_at", "role", "question", "answered", "seconds", "feedback"]],
            hide_index=True, width="stretch"
        )


# ---------------- ADMIN: USERS ----------------

def show_admin_users():

    st.subheader("User Management")
    st.write("Deactivated users can't log in or ask questions until "
             "they are activated again. New faculty accounts wait (🟡) until "
             "you approve them, since faculty can read HR and faculty policies.")

    try:
        response = requests.get(
            f"{API_BASE_URL}/admin/users",
            headers=auth_header(),
            timeout=10
        )
        users = response.json()["users"] if response.status_code == 200 else None
    except (requests.exceptions.RequestException, ValueError, KeyError):
        users = None

    if users is None:
        st.error("Unable to load users.")
        return

    for kind, text in st.session_state.admin_messages:
        (st.success if kind == "success" else st.error)(text)

    search = st.text_input("Search", placeholder="Name or email",
                           label_visibility="collapsed")

    if search:
        needle = search.lower()
        users = [u for u in users
                 if needle in u["full_name"].lower() or needle in u["email"].lower()]

    me = st.session_state.user.get("id")

    header = st.columns([3, 4, 1.5, 1.5, 1.6])
    for column, label in zip(header, ["Name", "Email", "Role", "Status", ""]):
        column.markdown(f"**{label}**")

    for user in users:

        name, email, role, status, action = st.columns([3, 4, 1.5, 1.5, 1.6],
                                                       vertical_alignment="center")
        name.write(user["full_name"])
        email.write(user["email"])
        role.write(user["role"].capitalize())
        pending = bool(user.get("pending_approval"))

        if pending:
            status.write("🟡 Waiting")
        else:
            status.write("🟢 Active" if user["is_active"] else "⚪ Inactive")

        if user["id"] == me:
            action.caption("You")
            continue

        if pending:
            label = "Approve"
        else:
            label = "Deactivate" if user["is_active"] else "Activate"

        if action.button(label, key=f"user_{user['id']}",
                         type="primary" if pending else "secondary"):

            try:
                response = requests.patch(
                    f"{API_BASE_URL}/admin/users/{user['id']}",
                    headers=auth_header(),
                    json={"is_active": not user["is_active"]},
                    timeout=10
                )
                st.session_state.admin_messages = [(
                    "success" if response.status_code == 200 else "error",
                    response.json().get("message") if response.status_code == 200
                    else get_error_message(response)
                )]
            except requests.exceptions.RequestException:
                st.session_state.admin_messages = [
                    ("error", "Unable to connect to the backend.")
                ]

            st.rerun()


# ---------------- ADMIN INTERFACE ----------------

ADMIN_SECTIONS = ["📄 Documents", "💬 Ask", "📊 Activity", "👥 Users"]


def clear_admin_messages():
    st.session_state.admin_messages = []


def show_admin_page():

    show_header("Administrator")

    section = st.segmented_control(
        "Section",
        ADMIN_SECTIONS,
        default=ADMIN_SECTIONS[0],
        key="admin_section",
        label_visibility="collapsed",
        on_change=clear_admin_messages
    ) or ADMIN_SECTIONS[0]

    st.write("")

    if section == "📄 Documents":
        show_admin_documents()

    elif section == "💬 Ask":
        st.caption("Ask about any category (academic, faculty, HR and IT), "
                   "for example to check a document you just uploaded.")
        show_chat(ADMIN_TOPICS, "Ask about any KSBL policy...")

    elif section == "📊 Activity":
        show_admin_activity()

    else:
        show_admin_users()


# ---------------- CUSTOM CSS ----------------

st.markdown("""
<style>

.stApp {
    background-color: #f5f6f8;
}

header, footer {
    visibility: hidden;
}

.block-container {
    padding: 1rem 1rem 0 1rem;
    max-width: 1500px;
}

/* Login panels */

.st-key-login_layout div[data-testid="stColumn"]:first-child,
.st-key-login_layout div[data-testid="column"]:first-child {
    background: linear-gradient(145deg, #173c78, #091a40);
    border-radius: 20px 0 0 20px;
    padding: 45px 35px;
    min-height: 95vh;
}

.st-key-login_layout div[data-testid="stColumn"]:last-child,
.st-key-login_layout div[data-testid="column"]:last-child {
    background-color: #ffffff;
    border-radius: 0 20px 20px 0;
    padding: 45px 55px;
    min-height: 95vh;
}

/* Login headings */

.left-heading {
    color: white;
    font-size: 34px;
    font-weight: 700;
    line-height: 1.3;
    margin-top: 65px;
}

.left-description {
    color: #c6d4ed;
    font-size: 16px;
    line-height: 1.7;
    margin-top: 18px;
}

.left-features {
    color: #e0e9f8;
    font-size: 14px;
    line-height: 2.8;
    margin-top: 25px;
}

.right-heading {
    color: #17243b;
    font-size: 32px;
    font-weight: 700;
    margin-top: 100px;
}

.right-description {
    color: #87909e;
    font-size: 14px;
    margin-bottom: 30px;
}

/* Inputs */

div[data-testid="stTextInput"] input {
    border-radius: 12px;
    height: 43px;
}

/* Buttons */

div.stButton > button {
    background-color: #214d9b;
    color: white;
    border-radius: 10px;
    height: 43px;
    border: none;
    width: 100%;
    font-weight: 600;
}

div.stButton > button:hover {
    background-color: #173b7b;
    color: white;
}

div[data-testid="stFormSubmitButton"] button {
    background-color: #214d9b;
    color: white;
    border-radius: 10px;
    height: 43px;
    width: 100%;
    border: none;
}

div[data-testid="stFormSubmitButton"] button:hover {
    background-color: #173b7b;
    color: white;
}

/* Header bar on the signed-in pages */

.st-key-app_header {
    background: #13284e;
    border-radius: 16px;
    padding: 14px 22px;
    margin-bottom: 18px;
    border-bottom: 4px solid #f5a623;
}

.st-key-app_header img {
    border-radius: 10px;
}

.header-title {
    color: #ffffff;
    font-size: 24px;
    font-weight: 700;
    line-height: 1.2;
}

.header-subtitle {
    color: #c6d4ed;
    font-size: 14px;
}

.header-user {
    color: #ffffff;
    font-size: 14px;
    font-weight: 600;
    text-align: right;
    line-height: 1.3;
    margin-bottom: 6px;
}

.header-user span {
    color: #f5a623;
    font-weight: 500;
}

.st-key-app_header div.stButton > button {
    background-color: transparent;
    border: 1px solid #c6d4ed;
    height: 34px;
}

.st-key-app_header div.stButton > button:hover {
    background-color: #f5a623;
    border-color: #f5a623;
    color: #13284e;
}

/* Chat messages as cards */

div[data-testid="stChatMessage"] {
    background-color: #ffffff;
    border: 1px solid #e3e8f1;
    border-radius: 14px;
    padding: 14px 18px;
}

div[data-testid="stChatMessageAvatarCustom"] img,
div[data-testid="stChatMessage"] img[alt="assistant avatar"] {
    border-radius: 8px;
}

.policy-passage {
    background: #f5f7fb;
    border-left: 3px solid #f5a623;
    border-radius: 6px;
    padding: 10px 14px;
    font-size: 14px;
    color: #33415c;
}

/* Chat history sidebar */

section[data-testid="stSidebar"] {
    background-color: #ffffff;
    border-right: 1px solid #e3e8f1;
}

section[data-testid="stSidebar"] div.stButton button {
    height: auto;
    min-height: 36px;
    padding: 6px 10px;
    font-weight: 500;
    font-size: 14px;
}

section[data-testid="stSidebar"] div.stButton button[data-testid="stBaseButton-secondary"] {
    background-color: transparent;
    color: #17243b;
    justify-content: flex-start;
    text-align: left;
}

section[data-testid="stSidebar"] div.stButton button[data-testid="stBaseButton-secondary"]:hover {
    background-color: #e8edf6;
    color: #17243b;
}

section[data-testid="stSidebar"] div.stButton button[data-testid="stBaseButton-primary"] {
    background-color: #e8edf6;
    color: #13284e;
    border-left: 3px solid #f5a623;
    justify-content: flex-start;
    text-align: left;
}

section[data-testid="stSidebar"] div.stButton button[data-testid="stBaseButton-tertiary"] {
    background-color: transparent;
    color: #87909e;
    width: auto;
}

section[data-testid="stSidebar"] div.stButton button[data-testid="stBaseButton-tertiary"]:hover {
    color: #c0392b;
}

section[data-testid="stSidebar"] .st-key-new_chat button {
    background-color: #214d9b !important;
    color: #ffffff !important;
    justify-content: center !important;
    margin-bottom: 8px;
}

/* Interface subtitle */

.student-subtitle {
    color: #87909e;
    font-size: 15px;
}

</style>
""", unsafe_allow_html=True)


# ---------------- AUTHENTICATED USER PAGE ----------------

if st.session_state.access_token:

    user = st.session_state.user

    if not user:
        logout()

    role = user.get("role", "").lower()

    # Select the correct protected endpoint
    dashboard_endpoints = {
        "student": "/student/dashboard",
        "faculty": "/faculty/dashboard",
        "admin": "/admin/dashboard"
    }

    if role not in dashboard_endpoints:

        st.error("Invalid user role.")

        if st.button("Logout"):
            logout()

    else:

        try:

            response = requests.get(
                f"{API_BASE_URL}{dashboard_endpoints[role]}",
                headers={
                    "Authorization": (
                        f"Bearer {st.session_state.access_token}"
                    )
                },
                timeout=10
            )

            if response.status_code == 200:

                if role == "student":
                    show_chat_page("student")

                elif role == "faculty":
                    show_chat_page("faculty")

                elif role == "admin":
                    show_admin_page()

            elif response.status_code == 401:

                st.error(
                    "Your session has expired. Please log in again."
                )

                logout()

            elif response.status_code == 403:

                st.error(
                    "You do not have permission to access this page."
                )

                logout()

            else:

                st.error(get_error_message(response))

                if st.button("Logout"):
                    logout()

        except requests.exceptions.RequestException:

            st.error(
                "Unable to connect to the backend server."
            )

            if st.button("Logout"):
                logout()


# ---------------- LOGIN / SIGNUP PAGE ----------------

else:

    with st.container(key="login_layout"):

        left, right = st.columns([1, 1], gap="small")

        # ---------------- LEFT PANEL ----------------

        with left:

            st.write("")

            if LOGO_PATH.exists():

                st.image(str(LOGO_PATH), width=145)

            else:

                st.markdown(
                    "<h2 style='color:white;'>KSBL</h2>",
                    unsafe_allow_html=True
                )

            st.markdown("""
                <div class="left-heading">
                    Your KSBL policies.<br>
                    Clear answers.
                </div>

                <div class="left-description">
                    Your AI-powered policy assistant.
                    Get quick, reliable answers to your questions
                    using KSBL's organizational documents and guidelines.
                </div>

                <div class="left-features">
                    ✓ Ask questions in natural language<br>
                    ✓ Find relevant policies and guidelines<br>
                    ✓ Get answers with document references<br>
                    ✓ Access information based on your role
                </div>
            """, unsafe_allow_html=True)

        # ---------------- RIGHT PANEL ----------------

        with right:

            st.write("")
            st.write("")
            st.write("")
            st.write("")

            # ---------------- LOGIN ----------------

            if st.session_state.auth_mode == "Login":

                st.markdown("""
                    <div class="right-heading">
                        Welcome back
                    </div>
                    <div class="right-description">
                        Sign in to access the KSBL Policy Assistant.
                    </div>
                """, unsafe_allow_html=True)

                if st.session_state.signup_message:

                    st.success(st.session_state.signup_message)

                    st.session_state.signup_message = None

                with st.form("login_form"):

                    email = st.text_input(
                        "Institutional Email",
                        placeholder="you@ksbl.edu.pk"
                    )

                    password = st.text_input(
                        "Password",
                        type="password",
                        placeholder="Enter your password"
                    )

                    login_button = st.form_submit_button("Sign in")

                    if login_button:

                        if not email or not password:

                            st.warning(
                                "Please enter your email and password."
                            )

                        else:

                            try:

                                response = requests.post(
                                    f"{API_BASE_URL}/auth/login",
                                    json={
                                        "email": email,
                                        "password": password
                                    },
                                    timeout=10
                                )

                                if response.status_code == 200:

                                    data = response.json()

                                    st.session_state.access_token = (
                                        data["access_token"]
                                    )

                                    st.session_state.user = data["user"]

                                    st.session_state.messages = []

                                    st.rerun()

                                else:

                                    st.error(get_error_message(response))

                            except requests.exceptions.ConnectionError:

                                st.error(
                                    "Cannot connect to the server. "
                                    "Please try again later."
                                )

                            except requests.exceptions.Timeout:

                                st.error(
                                    "The server took too long to respond."
                                )

                            except (
                                requests.exceptions.RequestException,
                                ValueError,
                                KeyError
                            ):

                                st.error(
                                    "Unable to process login. Please try again."
                                )

                st.markdown(
                    "<p style='text-align:center; color:#87909e;'>"
                    "Don't have an account?</p>",
                    unsafe_allow_html=True
                )

                if st.button("Sign up"):

                    st.session_state.auth_mode = "Signup"

                    st.rerun()

                show_privacy_notice()

            # ---------------- SIGNUP ----------------

            else:

                st.markdown("""
                    <div class="right-heading">
                        Create an account
                    </div>
                    <div class="right-description">
                        Register to access KSBL policies and guidelines.
                    </div>
                """, unsafe_allow_html=True)

                with st.form("signup_form"):

                    name = st.text_input(
                        "Full Name",
                        placeholder="Enter your full name"
                    )

                    email = st.text_input(
                        "Institutional Email",
                        placeholder="you@ksbl.edu.pk"
                    )

                    role = st.selectbox(
                        "Account Type",
                        ["Student", "Faculty"]
                    )

                    password = st.text_input(
                        "Create Password",
                        type="password"
                    )

                    confirm_password = st.text_input(
                        "Confirm Password",
                        type="password"
                    )

                    signup_button = st.form_submit_button(
                        "Create account"
                    )

                    if signup_button:

                        if not all([
                            name, email, password, confirm_password
                        ]):

                            st.warning("Please complete all fields.")

                        elif password != confirm_password:

                            st.error("Passwords do not match.")

                        elif len(password) < 8:

                            st.error(
                                "Password must be at least 8 characters."
                            )

                        else:

                            try:

                                response = requests.post(
                                    f"{API_BASE_URL}/auth/signup",
                                    json={
                                        "full_name": name,
                                        "email": email,
                                        "password": password,
                                        "role": role.lower()
                                    },
                                    timeout=10
                                )

                                if response.status_code == 200:

                                    if role.lower() == "faculty":
                                        st.session_state.signup_message = (
                                            response.json().get("message")
                                            or "Account created."
                                        )
                                    else:
                                        st.session_state.signup_message = (
                                            "Account created successfully! "
                                            "Please log in."
                                        )

                                    st.session_state.auth_mode = "Login"

                                    st.rerun()

                                else:

                                    st.error(get_error_message(response))

                            except requests.exceptions.ConnectionError:

                                st.error(
                                    "Cannot connect to the server. "
                                    "Please try again later."
                                )

                            except requests.exceptions.Timeout:

                                st.error(
                                    "The server took too long to respond."
                                )

                            except (
                                requests.exceptions.RequestException,
                                ValueError
                            ):

                                st.error(
                                    "Unable to create account. Please try again."
                                )

                st.markdown(
                    "<p style='text-align:center; color:#87909e;'>"
                    "Already have an account?</p>",
                    unsafe_allow_html=True
                )

                if st.button("Back to Login"):

                    st.session_state.auth_mode = "Login"

                    st.rerun()

                show_privacy_notice()
