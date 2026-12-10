"""
Questions in Roman Urdu (Urdu written in English letters, e.g.
"meri chuttiyan kitni hain?").

The policies are in English, so a Roman Urdu question is first translated
to English for the search. The online models answer in Roman Urdu; the
local model, which cannot write it reliably, answers in English.
"""

import re

# Common Roman Urdu words that are not English words. A question counts as
# Roman Urdu when it has at least MIN_URDU_WORDS of them.
URDU_WORDS = {
    "kya", "kia", "hai", "hain", "hy", "kitni", "kitna", "kitne",
    "mein", "main", "mai", "mujhe", "mujhay", "meri", "mera", "mere",
    "hum", "humein", "hamari", "hamara", "aap", "ap", "apni", "apna", "apne",
    "ka", "ki", "ke", "ko", "se", "sey", "ya", "aur", "bhi", "nahi", "nahin",
    "kaise", "kaisay", "kese", "kab", "kahan", "kyun", "kyon", "kon", "kaun",
    "agar", "toh", "tou", "wala", "wali", "wale", "liye", "lye", "sakta",
    "sakti", "sakte", "skta", "hoga", "hogi", "hoge", "hota", "hoti", "hote",
    "karna", "karni", "karne", "karun", "karoon", "krna", "kr", "karo",
    "batao", "bataen", "bataein", "btao", "chahiye", "chahye", "milti",
    "milta", "milte", "milegi", "milega", "chutti", "chuttiyan", "chhutti",
    "chhuttiyan", "wapas", "baad", "pehle", "saal", "mahine", "din",
    "jab", "tak", "abhi", "kuch", "sab", "zyada", "kam", "lekin", "magar",
}

MIN_URDU_WORDS = 2


def is_roman_urdu(question):

    words = re.findall(r"[a-z]+", (question or "").lower())
    found = sum(1 for word in words if word in URDU_WORDS)

    return found >= MIN_URDU_WORDS


TRANSLATE_PROMPT = (
    "Translate this question about university policy from Roman Urdu (Urdu "
    "written in English letters) into clear English, using the words a policy "
    "document would use. Keep names and numbers as they are.\n"
    "Examples:\n"
    "meri chuttiyan kitni hain? -> How many days of leave am I entitled to?\n"
    "fee wapas kab milti hai? -> When is the fee refunded?\n"
    "kam attendance ho to kya hoga? -> What happens if my attendance is low?\n"
    "Reply with the English question only, nothing else.\n\nQuestion: "
)


def to_english(question, call_llm):
    """English version of a Roman Urdu question, for the search.
    Falls back to the original question if the translation fails."""

    try:
        english = call_llm([{"role": "user", "content": TRANSLATE_PROMPT + question}])
    except Exception:
        return question

    english = (english or "").strip().strip('"').splitlines()
    english = english[0].strip() if english else ""

    return english or question

