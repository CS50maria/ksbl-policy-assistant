
import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")

client = OpenAI(api_key=api_key) if api_key else None


def generate_answer(question, retrieved_chunks):

    if not client:
        raise RuntimeError(
            "OPENAI_API_KEY is not configured in .env."
        )

    if not retrieved_chunks:
        return {
            "answer": (
                "I could not find relevant information in "
                "the available policy documents."
            ),
            "sources": []
        }

    # Prepare policy information for the AI
    context = ""

    sources = []

    for index, chunk in enumerate(retrieved_chunks, start=1):

        document_name = chunk.get("document_name", "Unknown")
        category = chunk.get("category", "Unknown")
        page = chunk.get("page")

        page_info = (
            f"Page {page}" if page is not None
            else "Page unavailable"
        )

        context += f"""
        SOURCE {index}
        Document: {document_name}
        Category: {category}
        {page_info}

        Content:
        {chunk["text"]}
        """

        source = {
            "document_name": document_name,
            "category": category,
            "page": page
        }

        if source not in sources:
            sources.append(source)

    # Instructions for the AI
    system_prompt = """
    You are the KSBL Policy Assistant.

    Answer questions using ONLY the provided policy context.

    Rules:
    1. Do not invent or assume university policies.
    2. If the context does not contain the answer,
       clearly say that the information is not available
       in the provided policy documents.
    3. Give clear and concise answers.
    4. Do not present assumptions as official policies.
    5. Do not invent document names or page numbers.
    """

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": f"""
                Policy context:
                {context}

                User question:
                {question}

                Answer based only on the policy context.
                """
            }
        ],
        temperature=0.2
    )

    answer = response.choices[0].message.content

    return {
        "answer": answer,
        "sources": sources
    }
