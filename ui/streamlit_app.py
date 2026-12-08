
import os
import streamlit as st
import requests

from pathlib import Path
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

if "auth_mode" not in st.session_state:
    st.session_state.auth_mode = "Login"

if "access_token" not in st.session_state:
    st.session_state.access_token = None

if "user" not in st.session_state:
    st.session_state.user = None

if "signup_message" not in st.session_state:
    st.session_state.signup_message = None

if "messages" not in st.session_state:
    st.session_state.messages = []

if "pending_question" not in st.session_state:
    st.session_state.pending_question = None


# ---------------- API ERROR HANDLING ----------------

def get_error_message(response):

    try:
        error = response.json().get("detail", "Request failed.")

        if isinstance(error, list):
            return "; ".join(
                str(item.get("msg", item)) for item in error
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

    st.rerun()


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

/* Login page panels */
.st-key-login_layout div[data-testid="column"]:first-child {
    background: linear-gradient(145deg, #173c78, #091a40);
    border-radius: 20px 0 0 20px;
    padding: 45px 35px;
    min-height: 95vh;
}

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

/* Student interface */
.student-subtitle {
    color: #87909e;
    font-size: 15px;
}

</style>
""", unsafe_allow_html=True)


# ---------------- STUDENT INTERFACE ----------------

def show_student_page():

    user = st.session_state.user
    student_name = user.get("name", "Student")

    st.title("KSBL Policy Assistant")

    st.markdown(
        f"### Welcome, {student_name}!"
    )

    st.markdown(
        '<p class="student-subtitle">'
        'Your university policy information assistant.'
        '</p>',
        unsafe_allow_html=True
    )

    st.divider()

    st.subheader("How can I help you today?")

    st.write("Choose a question or type your own below.")

    col1, col2 = st.columns(2)

    with col1:

        if st.button("📅 Attendance Policy"):
            st.session_state.pending_question = (
                "What is the attendance policy?"
            )
            st.rerun()

        if st.button("🎓 Grading Policy"):
            st.session_state.pending_question = (
                "How are grades calculated?"
            )
            st.rerun()

    with col2:

        if st.button("📝 Examination Policy"):
            st.session_state.pending_question = (
                "What is the examination policy?"
            )
            st.rerun()

        if st.button("📋 Leave Policy"):
            st.session_state.pending_question = (
                "What is the leave policy?"
            )
            st.rerun()

    st.divider()

    # Display previous messages

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):
            st.write(message["content"])

    # Chat input

    question = st.chat_input(
        "Ask anything about KSBL policies..."
    )

    if st.session_state.pending_question:
        question = st.session_state.pending_question
        st.session_state.pending_question = None

    if question:

        st.session_state.messages.append({
            "role": "user",
            "content": question
        })

        with st.chat_message("user"):
            st.write(question)

        answer = (
            "The policy assistant interface is ready. "
            "The AI document retrieval system will be connected "
            "in the next development stage."
        )

        with st.chat_message("assistant"):
            st.info(answer)

        st.session_state.messages.append({
            "role": "assistant",
            "content": answer
        })

    st.divider()

    if st.button("Logout"):
        logout()


# ---------------- AUTHENTICATED USER PAGE ----------------

if st.session_state.access_token:

    user = st.session_state.user

    if not user:
        logout()

    role = user.get("role", "").lower()

    # Student interface

    if role == "student":

        try:
            response = requests.get(
                f"{API_BASE_URL}/student/dashboard",
                headers={
                    "Authorization": (
                        f"Bearer {st.session_state.access_token}"
                    )
                },
                timeout=10
            )

            if response.status_code == 200:
                show_student_page()

            elif response.status_code == 401:
                st.error("Your session has expired. Please log in again.")
                logout()

            elif response.status_code == 403:
                st.error("You do not have permission to access this page.")
                logout()

            else:
                st.error(get_error_message(response))

                if st.button("Logout"):
                    logout()

        except requests.exceptions.RequestException:
            st.error("Unable to connect to the backend server.")

            if st.button("Logout"):
                logout()

    
    # Faculty interface

    elif role == "faculty":

        faculty_name = user.get("name", "Faculty Member")

        st.title("KSBL Policy Assistant")

        st.markdown(f"### Welcome, {faculty_name}!")

        st.caption(
            "Your faculty policy information assistant."
        )

        st.divider()

        st.subheader("How can I help you today?")

        col1, col2 = st.columns(2)

        with col1:

            if st.button("📅 Faculty Attendance Policy"):
                st.session_state.pending_question = (
                    "What is the faculty attendance policy?"
                )
                st.rerun()

            if st.button("📝 Examination Procedures"):
                st.session_state.pending_question = (
                    "What are the examination procedures for faculty?"
                )
                st.rerun()

        with col2:

            if st.button("🏖️ Leave Entitlements"):
                st.session_state.pending_question = (
                    "What are the faculty leave entitlements?"
                )
                st.rerun()

            if st.button("🎓 Grading Policy"):
                st.session_state.pending_question = (
                    "What is the grading policy?"
                )
                st.rerun()

        st.divider()

        for message in st.session_state.messages:

            with st.chat_message(message["role"]):
                st.write(message["content"])

        question = st.chat_input(
            "Ask anything about faculty policies..."
        )

        if st.session_state.pending_question:
            question = st.session_state.pending_question
            st.session_state.pending_question = None

        if question:

            st.session_state.messages.append({
                "role": "user",
                "content": question
            })

            with st.chat_message("user"):
                st.write(question)

            answer = (
                "The faculty policy assistant is ready. "
                "AI document retrieval will be connected later."
            )

            with st.chat_message("assistant"):
                st.info(answer)

            st.session_state.messages.append({
                "role": "assistant",
                "content": answer
            })

        st.divider()

        if st.button("Logout"):
            logout()


    # Admin interface 

elif role == "admin":

    admin_name = user.get("name", "Administrator")

    st.title("KSBL Policy Assistant")

    st.markdown(f"### Welcome, {admin_name}!")

    st.caption("Administrator interface")

    st.divider()

    st.subheader("Policy Document Management")

    st.write(
        "Upload KSBL policy documents to make them available "
        "to the AI Policy Assistant."
    )

    uploaded_files = st.file_uploader(
        "Choose policy documents",
        type=["pdf", "docx", "txt"],
        accept_multiple_files=True
    )

    if uploaded_files:
        st.write("Selected documents:")

        for file in uploaded_files:
            st.write(f"📄 {file.name}")

        st.info(
            "Document processing and storage will be connected "
            "when we implement the RAG system."
        )

    st.divider()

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
