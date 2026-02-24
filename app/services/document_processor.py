"""Document parsing and chunking."""

import logging
import re
from pathlib import Path
from typing import List

import pdfplumber
from docx import Document as DocxDocument
from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)

# Approx 512 tokens for Russian (~4 chars/token)
CHUNK_SIZE = 2000
CHUNK_OVERLAP = 200
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def _clean_text(text: str) -> str:
    """Remove extra whitespace, page numbers, headers/footers."""
    if not text:
        return ""
    # Normalize whitespace
    text = re.sub(r"\s+", " ", text)
    # Remove common page number patterns
    text = re.sub(r"\n\s*\d+\s*\n", "\n", text)
    text = re.sub(r"^\d+\s*$", "", text, flags=re.MULTILINE)
    return text.strip()


def parse_pdf(file_path: str) -> str:
    """Extract text from PDF using pdfplumber."""
    text_parts = []
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return _clean_text("\n".join(text_parts))


def parse_docx(file_path: str) -> str:
    """Extract text from DOCX using python-docx."""
    doc = DocxDocument(file_path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return _clean_text("\n".join(paragraphs))


def parse_txt(file_path: str) -> str:
    """Read plain text file."""
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        return _clean_text(f.read())


def parse_document(file_path: str) -> str:
    """
    Parse document based on extension.
    Supports .pdf, .docx, .txt.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {suffix}. Allowed: {ALLOWED_EXTENSIONS}")

    if suffix == ".pdf":
        return parse_pdf(file_path)
    elif suffix == ".docx":
        return parse_docx(file_path)
    elif suffix == ".txt":
        return parse_txt(file_path)
    else:
        raise ValueError(f"Unsupported file type: {suffix}")


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    """
    Split text into chunks using RecursiveCharacterTextSplitter.
    chunk_size and overlap are in characters (approx tokens * 4 for Russian).
    """
    if not text or not text.strip():
        return []

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=overlap,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_text(text)
    return [c.strip() for c in chunks if c.strip()]


def process_document(file_path: str) -> List[str]:
    """
    Parse document and return list of text chunks.
    """
    text = parse_document(file_path)
    return chunk_text(text)
