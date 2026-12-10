"""Turn an uploaded file into plain text, safely.

Files are checked by extension *and* content (magic bytes), size-limited, and Office files are
checked for zip bombs before parsing. Nothing here runs macros or follows external links.
"""

import io
import zipfile

MAX_UNZIPPED_BYTES = 50 * 1024 * 1024
MAX_TEXT_CHARS = 400_000
MAX_SHEET_ROWS = 5_000

KINDS = {".pdf": "pdf", ".docx": "docx", ".xlsx": "xlsx", ".txt": "txt", ".md": "txt"}


class ExtractError(Exception):
    """The file cannot be read. The message is shown to the user."""


def kind_for(filename: str) -> str:
    name = filename.lower()
    for ext, kind in KINDS.items():
        if name.endswith(ext):
            return kind
    raise ExtractError("Only PDF, Word (.docx), Excel (.xlsx) and text files can be added.")


def _check_zip(data: bytes) -> None:
    if not data.startswith(b"PK\x03\x04"):
        raise ExtractError("This file is not a valid Word or Excel file.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            if sum(i.file_size for i in zf.infolist()) > MAX_UNZIPPED_BYTES:
                raise ExtractError("This file is too large once opened.")
    except zipfile.BadZipFile as exc:
        raise ExtractError("This file is damaged and cannot be opened.") from exc


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    if not data.startswith(b"%PDF"):
        raise ExtractError("This file is not a valid PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractError("Password-protected PDFs cannot be added.")
        parts: list[str] = []
        total = 0
        for page in reader.pages:
            text = page.extract_text() or ""
            parts.append(text)
            total += len(text)
            if total > MAX_TEXT_CHARS:
                break
        return "\n\n".join(parts)
    except PdfReadError as exc:
        raise ExtractError("This PDF is damaged and cannot be read.") from exc


def _docx(data: bytes) -> str:
    import docx

    _check_zip(data)
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:  # python-docx raises several types for bad files
        raise ExtractError("This Word file cannot be read.") from exc
    lines = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(lines)


def _xlsx(data: bytes) -> str:
    from openpyxl import load_workbook

    _check_zip(data)
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several types for bad files
        raise ExtractError("This Excel file cannot be read.") from exc
    lines: list[str] = []
    try:
        for sheet in workbook.worksheets:
            lines.append(f"# Sheet: {sheet.title}")
            for i, row in enumerate(sheet.iter_rows(values_only=True)):
                if i >= MAX_SHEET_ROWS:
                    break
                cells = ["" if v is None else str(v) for v in row]
                if any(cells):
                    lines.append(" | ".join(cells).rstrip(" |"))
    finally:
        workbook.close()
    return "\n".join(lines)


def _txt(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ExtractError("Text files must be saved as UTF-8.") from exc


def extract_text(kind: str, data: bytes) -> str:
    text = {"pdf": _pdf, "docx": _docx, "xlsx": _xlsx, "txt": _txt}[kind](data)
    text = text.replace("\x00", "").strip()[:MAX_TEXT_CHARS]
    if not text:
        raise ExtractError("No text was found in this file (scanned PDFs are not supported yet).")
    return text


def chunk_text(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    """Split on paragraph boundaries into pieces of about `size` characters, with overlap."""
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        while len(para) > size:  # very long paragraph: hard split
            head, para = para[:size], para[size - overlap :]
            if current:
                chunks.append(current)
                current = ""
            chunks.append(head)
        if len(current) + len(para) + 1 > size and current:
            chunks.append(current)
            current = current[-overlap:] + "\n" + para
        else:
            current = f"{current}\n{para}" if current else para
    if current:
        chunks.append(current)
    return chunks
