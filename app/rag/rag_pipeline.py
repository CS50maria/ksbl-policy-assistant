
from app.rag.retriever import retrieve_relevant_chunks
from app.rag.answer_generator import generate_answer


# Define which policy categories each role can access
# - IT usage rules (accounts, Wi-Fi, labs) apply to everyone on campus
# - HR policies apply to employees, so faculty see them but students don't
ROLE_PERMISSIONS = {
    "student": ["academic", "it"],
    "faculty": ["academic", "faculty", "hr", "it"],
    "admin": ["academic", "faculty", "hr", "it"]
}


def ask_policy_assistant(question, user_role):

    # Check user role
    if user_role not in ROLE_PERMISSIONS:
        raise PermissionError("Invalid user role.")

    allowed_categories = ROLE_PERMISSIONS[user_role]

    # Step 1: Retrieve relevant policy chunks
    retrieved_chunks = retrieve_relevant_chunks(
        question=question,
        allowed_categories=allowed_categories,
        top_k=5
    )

    # Step 2: Generate an answer using Groq
    result = generate_answer(
        question=question,
        retrieved_chunks=retrieved_chunks
    )

    # Step 3: Return answer and citations
    return {
        "success": True,
        "answer": result["answer"],
        "sources": result["sources"]
    }
