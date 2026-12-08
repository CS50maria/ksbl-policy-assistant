
import streamlit as st


def show_student_page():

    user = st.session_state.get("user", {})
    student_name = user.get("name", "Student")

    st.set_page_config(
        page_title="Student Policy Assistant",
        page_icon="🎓",
        layout="wide"
    )

    # ---------------- HEADER ----------------

    st.title("KSBL Policy Assistant")
    st.write(f"Welcome, {student_name}!")
    st.caption("Your university policy information assistant.")

    st.divider()

    # ---------------- SUGGESTED QUESTIONS ----------------

    st.subheader("How can I help you today?")

    col1, col2 = st.columns(2)

    with col1:
        if st.button("What is the attendance policy?"):
            st.session_state.question = "What is the attendance policy?"

        if st.button("How are grades calculated?"):
            st.session_state.question = "How are grades calculated?"

    with col2:
        if st.button("What is the examination policy?"):
            st.session_state.question = "What is the examination policy?"

        if st.button("What is the leave policy?"):
            st.session_state.question = "What is the leave policy?"

    st.divider()

    # ---------------- CHAT AREA ----------------

    if "messages" not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):
            st.write(message["content"])

    question = st.chat_input("Ask anything about KSBL policies...")

    if "question" in st.session_state:
        question = st.session_state.pop("question")

    if question:

        st.session_state.messages.append({
            "role": "user",
            "content": question
        })

        with st.chat_message("user"):
            st.write(question)

        with st.chat_message("assistant"):
            st.write(
                "The AI policy assistant will answer your question "
                "once the RAG backend is connected."
            )

        st.session_state.messages.append({
            "role": "assistant",
            "content": (
                "The AI policy assistant will answer your question "
                "once the RAG backend is connected."
            )
        })


    # ---------------- LOGOUT ----------------

    st.divider()

    if st.button("Logout"):
        st.session_state.access_token = None
        st.session_state.user = None
        st.session_state.messages = []
        st.rerun()


if __name__ == "__main__":
    show_student_page()
