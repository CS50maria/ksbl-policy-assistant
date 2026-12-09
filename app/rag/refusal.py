"""
Detect when the assistant could not answer from the policies.

The prompt asks the model to reply with NOT_FOUND_ANSWER when the policies
don't cover a question, but small models often word it differently, so
is_refusal() also accepts common variations. Used by the app (to hide
sources and log unanswered questions) and by the evaluation.
"""

NOT_FOUND_ANSWER = "I could not find this in the available policy documents."

REFUSAL_PHRASES = [
    "could not find this in the available policy",
    "not available", "unavailable", "could not find", "couldn't find",
    "cannot find", "can't find", "unable to find", "does not contain",
    "doesn't contain", "does not include", "doesn't include",
    "does not mention", "doesn't mention", "not mentioned", "no information",
    "not provided", "not specified", "not covered", "not in the provided",
    "no relevant", "not found", "do not have information",
    "don't have information", "not able to provide", "cannot provide",
    "can't provide", "cannot answer", "can't answer"
]


def is_refusal(answer):
    """True when the answer says the policies don't cover the question.

    Refusals are short. A longer answer that starts with "the policy does
    not mention X, but..." and then explains the rule is a real answer, so
    only short answers with a refusal phrase near the start count.
    """

    text = " ".join((answer or "").lower().replace("’", "'").split())

    if len(text) > 250:
        return False

    return any(phrase in text[:160] for phrase in REFUSAL_PHRASES)
