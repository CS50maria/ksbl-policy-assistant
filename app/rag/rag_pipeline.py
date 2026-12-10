
import re

from app.rag.retriever import retrieve_relevant_chunks, tokenize
from app.rag.answer_generator import (
    answer_messages,
    call_llm,
    collect_sources,
    generate_answer,
    model_name,
    stream_llm
)
from app.rag.refusal import NOT_FOUND_ANSWER, is_refusal
from app.rag.roman_urdu import is_roman_urdu, to_english


# Define which policy categories each role can access
# - IT usage rules (accounts, Wi-Fi, labs) apply to everyone on campus
# - HR policies apply to employees, so faculty see them but students don't
ROLE_PERMISSIONS = {
    "student": ["academic", "it"],
    "faculty": ["academic", "faculty", "hr", "it"],
    "admin": ["academic", "faculty", "hr", "it"]
}

# A follow-up ("what about faculty?", "and if I have a certificate?") is
# searched together with the previous question, so the search knows what it
# refers to. Only short questions that sound like a follow-up, and only when
# the question finds nothing on its own.
FOLLOW_UP_MAX_WORDS = 12
FOLLOW_UP_CUES = re.compile(
    r"^(and|but|also|so|what about|how about|what if|and if|then)\b"
    r"|\b(it|that|this|these|those|they|them|there|same)\b",
    re.IGNORECASE
)


def is_follow_up(question, history):
    return (
        bool(history)
        and len(question.split()) <= FOLLOW_UP_MAX_WORDS
        and bool(FOLLOW_UP_CUES.search(question.strip()))
    )


def _retrieve(question, user_role, history):

    if user_role not in ROLE_PERMISSIONS:
        raise PermissionError("Invalid user role.")

    categories = ROLE_PERMISSIONS[user_role]
    chunks = retrieve_relevant_chunks(question, categories, top_k=5)

    if chunks or not is_follow_up(question, history):
        return chunks

    previous = next(
        (m.get("content", "") for m in reversed(history) if m.get("role") == "user"),
        ""
    )

    return retrieve_relevant_chunks(f"{previous} {question}", categories, top_k=5)


# A source is shown under an answer only if the answer uses its wording:
# at least this many of the source's words, or one of its numbers.
SOURCE_MIN_SHARED_WORDS = 4


def _words(text):
    # Longer words and numbers like 80 or 4.2 (single digits such as
    # section numbers match too easily)
    return {t for t in tokenize(text) if len(t) > 3 or (t[0].isdigit() and len(t) > 1)}


def sources_used(answer, sources):
    """Drop sources the answer did not draw on (e.g. a "Contact" section
    that was retrieved but not used). The best match is always kept."""

    answer_words = _words(answer)
    used = []

    for index, source in enumerate(sources):

        shared = answer_words & _words(source["passage"])
        shares_number = any(word[0].isdigit() for word in shared)

        if index == 0 or shares_number or len(shared) >= SOURCE_MIN_SHARED_WORDS:
            used.append(source)

    return used


def _finish(answer, chunks, model=None):
    """Final result. A refusal shows no sources: nothing was used."""

    retrieved = collect_sources(chunks)
    answered = bool(chunks) and not is_refusal(answer)

    return {
        "success": True,
        "answer": answer,
        "answered": answered,
        "sources": sources_used(answer, retrieved) if answered else [],
        # Everything the search returned, for logging and the evaluation
        "retrieved_sources": retrieved,
        # The model that wrote the answer (None if no model was needed)
        "model": model
    }


def _in_english(question):
    """(English question, Roman Urdu original or None). Roman Urdu questions
    are translated to English for the search; the answer is in Roman Urdu."""

    if is_roman_urdu(question):
        return to_english(question, call_llm), question

    return question, None


def ask_policy_assistant(question, user_role, history=None):
    """Answer in one go."""

    question, roman_urdu = _in_english(question)
    chunks = _retrieve(question, user_role, history)
    result = generate_answer(question, chunks, history, roman_urdu)

    return _finish(result["answer"], chunks, model_name() if chunks else None)


def stream_policy_assistant(question, user_role, history=None):
    """
    Yield ("token", text) pieces while the answer is written, then
    ("done", result) with the same result as ask_policy_assistant.
    """

    question, roman_urdu = _in_english(question)
    chunks = _retrieve(question, user_role, history)

    if not chunks:
        yield "token", NOT_FOUND_ANSWER
        yield "done", _finish(NOT_FOUND_ANSWER, chunks)
        return

    parts = []

    for text in stream_llm(*answer_messages(question, chunks, history, roman_urdu)):
        parts.append(text)
        yield "token", text

    yield "done", _finish("".join(parts), chunks, model_name())
