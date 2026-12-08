
from pathlib import Path
import fitz
from docx import Document


def extract_pdf_text(file_path):

    text = []

    pdf = fitz.open(file_path)

    for page_number, page in enumerate(pdf, start=1):

        page_text = page.get_text()

        if page_text.strip():

            text.append({
                "page": page_number,
                "text": page_text
            })

    pdf.close()

    return text


def extract_docx_text(file_path):

    document = Document(file_path)

    text = "\n".join(
        paragraph.text
        for paragraph in document.paragraphs
        if paragraph.text.strip()
    )

    return [{
        "page": None,
        "text": text
    }]


def extract_txt_text(file_path):

    text = Path(file_path).read_text(
        encoding="utf-8"
    )

    return [{
        "page": None,
        "text": text
    }]


def extract_document_text(file_path):

    file_path = Path(file_path)

    extension = file_path.suffix.lower()

    if extension == ".pdf":
        return extract_pdf_text(file_path)

    elif extension == ".docx":
        return extract_docx_text(file_path)

    elif extension == ".txt":
        return extract_txt_text(file_path)

    else:
        raise ValueError(
            "Unsupported document format."
        )
