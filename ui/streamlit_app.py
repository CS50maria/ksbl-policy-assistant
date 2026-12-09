
import os
import streamlit as st
import requests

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


# ---------------- PAGE CONFIG ----------------

st.set_page_config(
    page_title="KSBL Policy Assistant",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="collapsed"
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
    "admin_messages": []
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

    # The topic picker owns this key; it may be removed but not reassigned
    st.session_state.pop("selected_topic", None)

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


# ---------------- CHAT API ----------------

def send_chat_message(question):
    """Ask the backend. Returns (result, error_message); one of them is None."""

    token = st.session_state.access_token

    try:

        response = requests.post(
            f"{API_BASE_URL}/chat",
            headers={
                "Authorization": f"Bearer {token}"
            },
            json={
                "question": question
            },
            timeout=120
        )

        if response.status_code == 401:
            st.error("Your session has expired. Please log in again.")
            logout()

        if response.status_code == 403:
            return None, "You do not have permission to access this resource."

        if response.status_code != 200:
            return None, get_error_message(response)

        return response.json(), None

    except requests.exceptions.Timeout:
        return None, "The AI response took too long. Please try again."

    except requests.exceptions.ConnectionError:
        return None, "Cannot connect to the backend server."

    except (requests.exceptions.RequestException, ValueError):
        return None, "Unable to process your question. Please try again."


# ---------------- DISPLAY CHAT HISTORY ----------------

def render_message(message):

    if message.get("error"):
        st.error(message["content"])
        return

    st.write(message["content"])

    # Display policy citations
    sources = message.get("sources", [])

    if sources:

        st.markdown("**Sources:**")

        for source in sources:

            document = source.get(
                "document_name", "Unknown document"
            )

            page = source.get("page")

            category = source.get("category", "")

            citation = f"📄 {document}"

            if page is not None:
                citation += f" — Page {page}"

            if category:
                citation += f" ({category})"

            st.caption(citation)


def display_messages():

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):
            render_message(message)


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

    with st.chat_message("user"):
        st.write(question)

    with st.chat_message("assistant"):

        with st.spinner("Searching policies and generating your answer..."):

            result, error = send_chat_message(question)

            if result:
                message = {
                    "role": "assistant",
                    "content": result.get("answer", "No answer was returned."),
                    "sources": result.get("sources", [])
                }
            else:
                message = {
                    "role": "assistant",
                    "content": error,
                    "error": True
                }

            # Put the reply right after its own question
            position = next(
                i for i, item in enumerate(history) if item is user_message
            )
            history.insert(position + 1, message)

        render_message(message)

    # Redraw so answers to earlier questions that arrived meanwhile show up
    st.rerun()


# ---------------- STUDENT / FACULTY CHAT ----------------

def show_chat_page(role):

    user = st.session_state.user

    if role == "student":

        name = user.get("name", "Student")

        subtitle = "Your university policy information assistant."

        topics = STUDENT_TOPICS

        chat_placeholder = "Ask anything about KSBL policies..."

    else:

        name = user.get("name", "Faculty Member")

        subtitle = "Your faculty policy information assistant."

        topics = FACULTY_TOPICS

        chat_placeholder = "Ask anything about faculty policies..."

    st.title("KSBL Policy Assistant")

    st.markdown(f"### Welcome, {name}!")

    st.markdown(
        f'<p class="student-subtitle">{subtitle}</p>',
        unsafe_allow_html=True
    )

    st.divider()

    st.subheader("How can I help you today?")

    st.write("Pick a topic, or type your own question below.")

    # A topic from the other role's list can't be selected here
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

            if column.button(suggested, key=f"suggest_{topic}_{index}"):
                st.session_state.pending_question = suggested
                st.rerun()

    st.divider()

    # Display previous conversation
    display_messages()

    # Chat input
    question = st.chat_input(chat_placeholder)

    # Handle suggested questions
    if st.session_state.pending_question:

        question = st.session_state.pending_question

        st.session_state.pending_question = None

    if question:
        process_question(question)

    st.divider()

    if st.button("Logout"):
        logout()


# ---------------- ADMIN INTERFACE ----------------

def show_admin_page():

    user = st.session_state.user
    admin_name = user.get("name", "Administrator")

    st.title("KSBL Policy Assistant")
    st.markdown(f"### Welcome, {admin_name}!")
    st.caption("Administrator interface")

    st.divider()

    # ---------------- POLICY DOCUMENT UPLOAD ----------------

    st.subheader("Policy Document Management")

    st.write(
        "Upload KSBL policy documents to make them available "
        "to the AI Policy Assistant."
    )

    token = st.session_state.access_token
    auth_header = {"Authorization": f"Bearer {token}"}

    category = st.selectbox(
        "Select Policy Category",
        ["academic", "faculty", "hr", "it"],
        format_func=lambda value: value.capitalize()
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
                        headers=auth_header,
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

    # ---------------- UPLOADED DOCUMENTS ----------------

    st.subheader("Uploaded Documents")

    try:

        response = requests.get(
            f"{API_BASE_URL}/admin/policies",
            headers=auth_header,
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
                        headers=auth_header,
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

    st.divider()

    # ---------------- USER MANAGEMENT ----------------

    st.subheader("User Management")

    st.write(
        "Manage student and faculty accounts, including "
        "activating and deactivating accounts."
    )

    st.info(
        "User management functionality will be implemented later."
    )

    st.divider()

    if st.button("Logout"):
        logout()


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
