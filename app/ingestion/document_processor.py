
from pathlib import Path
import fitz
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph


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
    """
    Read paragraphs and tables in document order.

    Word headings become "## Heading" lines so the chunker can keep each
    rule with its section; each table row becomes one line such as
    "Grade: A | Marks: 85 and above | GPA: 4.0".
    """

    document = Document(file_path)
    lines = []

    for block in document.element.body.iterchildren():

        tag = block.tag.split("}")[-1]

        if tag == "p":

            paragraph = Paragraph(block, document)
            text = paragraph.text.strip()

            if not text:
                continue

            style = (paragraph.style.name or "").lower() if paragraph.style else ""

            if style.startswith("heading") or style == "title":
                lines.append(f"## {text}")
            else:
                lines.append(text)

        elif tag == "tbl":

            table = Table(block, document)
            rows = [
                [" ".join(cell.text.split()) for cell in row.cells]
                for row in table.rows
            ]

            if not rows:
                continue

            header = rows[0]

            for row in rows[1:] or rows:

                # Merged cells repeat their text; keep each value once
                cells = []
                for index, value in enumerate(row):
                    if value and (index == 0 or value != row[index - 1]):
                        label = header[index] if rows[1:] and index < len(header) else ""
                        cells.append(f"{label}: {value}" if label and label != value else value)

                if cells:
                    lines.append(" | ".join(cells) + ".")

    return [{
        "page": None,
        "text": "\n".join(lines)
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
