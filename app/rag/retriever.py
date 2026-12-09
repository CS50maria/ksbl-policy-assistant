"""
Find the policy chunks that answer a question.

Hybrid search:
1. Meaning search: ChromaDB compares the question's embedding with every
   chunk's (finds "dropping the course" -> attendance rule).
2. Keyword search: BM25 scores chunks that contain the question's exact
   words (finds "rule 4.2", "PKR 2,000", "HEC").
3. The two rankings are merged with reciprocal rank fusion, so a chunk
   that ranks well in both comes first.

Only chunks in the categories the user's role allows are ever searched,
and a relevance filter drops anything too far from the question, so
unrelated questions get no chunks (and the assistant says so).
"""

import math
import re
from collections import Counter

from app.ingestion.vector_store import get_collection


# ---------------- RELEVANCE FILTER ----------------
# ChromaDB returns a distance for each chunk (squared L2 on normalized
# embeddings: 0 = identical, 2 = unrelated, lower is closer).
# Measured on the sample policies (evaluation/eval_set.json): questions
# the policies answer had a closest chunk at 0.20-0.65; unrelated ones
# ("cricket", "hi", "write a poem") at 0.86 or more, but some near-misses
# ("cafeteria menu" 0.75, "hostel fee" 0.68) come close. Those are left
# to the model, which is told to say when the policies don't cover it.

# Meaning-search chunks further than this are not used.
RELEVANCE_MAX_DISTANCE = 0.72

# Meaning-search chunks much further than the best match are dropped, so
# an answer only cites the documents it actually came from.
RELEVANCE_MARGIN = 0.15

# Keyword search can add a chunk the meaning search missed, but only when
# the chunk shares at least this many of the question's words (answerable
# questions matched 2-6 words of their best chunk, unrelated ones at most 1)
# and is within the looser distance limit, e.g. "HEC recognized journal
# bonus" at 0.80. Chunks both searches found are simply ranked higher.
KEYWORD_MIN_MATCHES = 3
KEYWORD_MAX_DISTANCE = 0.90

# How many candidates each search contributes before merging
CANDIDATES = 40
KEYWORD_TOP = 3

# Reciprocal rank fusion constant (the usual value)
RRF_K = 60


# ---------------- KEYWORD SEARCH (BM25) ----------------

STOPWORDS = set("""
a an and are as at be by can do does for from get have how i if in is it
its me my of on or per should so than that the their them there this to
was what when where which who will with would you your am any much many
about
""".split())

TOKEN = re.compile(r"\d+(?:\.\d+)*|[a-z]+")


def tokenize(text):
    return [t for t in TOKEN.findall(text.lower()) if t not in STOPWORDS]


def bm25_scores(query_tokens, documents, k1=1.5, b=0.75):
    """Score each document for the query with the standard BM25 formula."""

    tokenized = [tokenize(d) for d in documents]
    count = len(tokenized)

    if not count or not query_tokens:
        return [0.0] * count

    average_length = sum(len(t) for t in tokenized) / count
    document_frequency = Counter(
        token for tokens in tokenized for token in set(tokens)
    )

    scores = []

    for tokens in tokenized:

        frequencies = Counter(tokens)
        score = 0.0

        for token in set(query_tokens):

            if token not in frequencies:
                continue

            df = document_frequency[token]
            idf = math.log(1 + (count - df + 0.5) / (df + 0.5))
            tf = frequencies[token]
            score += idf * tf * (k1 + 1) / (
                tf + k1 * (1 - b + b * len(tokens) / average_length)
            )

        scores.append(score)

    return scores


# ---------------- HYBRID RETRIEVAL ----------------

def retrieve_relevant_chunks(
    question,
    allowed_categories,
    top_k=5
):

    if not question.strip():
        raise ValueError("Please provide a question.")

    if not allowed_categories:
        raise ValueError("No permitted policy categories provided.")

    collection = get_collection()
    category_filter = {"category": {"$in": list(allowed_categories)}}

    # Meaning search over the permitted categories only. The candidate
    # pool is large enough that every keyword hit also has a distance.
    results = collection.query(
        query_texts=[question],
        n_results=CANDIDATES,
        where=category_filter,
        include=["documents", "metadatas", "distances"]
    )

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    if not documents:
        return []

    best_distance = min(distances)

    # Rank 1: meaning search (already sorted by distance)
    vector_ranked = [
        index for index, distance in enumerate(distances)
        if distance <= RELEVANCE_MAX_DISTANCE
        and distance <= best_distance + RELEVANCE_MARGIN
    ]

    # Rank 2: keyword search among the same candidates. A strong keyword
    # match may be a bit further in meaning, but never past the hard limit.
    question_tokens = tokenize(question)
    scores = bm25_scores(question_tokens, documents)

    in_vector = set(vector_ranked)

    def keyword_ok(index):
        if index in in_vector:
            return True
        matches = len(set(question_tokens) & set(tokenize(documents[index])))
        return matches >= KEYWORD_MIN_MATCHES and distances[index] <= KEYWORD_MAX_DISTANCE

    keyword_ranked = [
        index for index in sorted(
            range(len(documents)), key=lambda i: scores[i], reverse=True
        )
        if scores[index] > 0 and keyword_ok(index)
    ][:KEYWORD_TOP]

    # Neither search found anything close: the policies don't cover this
    if not vector_ranked and not keyword_ranked:
        return []

    # Merge both rankings with reciprocal rank fusion
    fused = Counter()
    for rank, index in enumerate(vector_ranked):
        fused[index] += 1 / (RRF_K + rank + 1)
    for rank, index in enumerate(keyword_ranked):
        fused[index] += 1 / (RRF_K + rank + 1)

    retrieved_chunks = []

    for index, _ in fused.most_common(top_k):

        metadata = metadatas[index]

        retrieved_chunks.append({
            "text": documents[index],
            "document_name": metadata.get("document_name"),
            "category": metadata.get("category"),
            "page": metadata.get("page"),
            "section": metadata.get("section"),
            "distance": distances[index],
            "keyword_score": round(scores[index], 2)
        })

    return retrieved_chunks
