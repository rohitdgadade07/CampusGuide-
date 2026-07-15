"""
utils/pdf_processor.py — PDF Text Extraction & Chunking
=========================================================
Handles reading PDF files, extracting clean text,
and splitting the text into overlapping chunks ready
for embedding and storage in ChromaDB.
"""

import os
import logging
import re
from typing import List, Dict, Any

import pdfplumber
import PyPDF2

logger = logging.getLogger(__name__)


class PDFProcessor:
    """Extracts text from PDF files and splits it into chunks."""

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 150):
        """
        Args:
            chunk_size:    Maximum number of characters per chunk.
            chunk_overlap: Number of characters shared between adjacent chunks.
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    # ----------------------------------------------------------
    # Public API
    # ----------------------------------------------------------

    def process_pdf(self, file_path: str, metadata: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """
        Main entry point: extract text from a PDF, chunk it, and
        return a list of chunk dicts ready for ChromaDB.

        Args:
            file_path: Absolute or relative path to the PDF file.
            metadata:  Optional dict with extra metadata (category, filename, etc.)

        Returns:
            List of dicts: [{text, metadata, chunk_index}, ...]
        """
        logger.info(f"Processing PDF: {file_path}")
        metadata = metadata or {}

        # Try pdfplumber first (better layout handling), fall back to PyPDF2
        text = self._extract_with_pdfplumber(file_path)
        if not text or len(text.strip()) < 50:
            logger.warning(f"pdfplumber yielded little text — retrying with PyPDF2: {file_path}")
            text = self._extract_with_pypdf2(file_path)

        if not text or not text.strip():
            logger.error(f"Could not extract any text from: {file_path}")
            return []

        text = self._clean_text(text)
        chunks = self._split_into_chunks(text)

        result = []
        for idx, chunk in enumerate(chunks):
            chunk_meta = {
                **metadata,
                "chunk_index": idx,
                "total_chunks": len(chunks),
                "source": os.path.basename(file_path),
                "char_count": len(chunk),
            }
            result.append({"text": chunk, "metadata": chunk_meta})

        logger.info(f"Produced {len(result)} chunks from '{os.path.basename(file_path)}'")
        return result

    def get_pdf_info(self, file_path: str) -> Dict[str, Any]:
        """Return basic metadata about a PDF (page count, file size)."""
        info = {
            "pages": 0,
            "file_size_kb": round(os.path.getsize(file_path) / 1024, 1),
            "filename": os.path.basename(file_path),
        }
        try:
            with open(file_path, "rb") as fh:
                reader = PyPDF2.PdfReader(fh)
                info["pages"] = len(reader.pages)
        except Exception as exc:
            logger.warning(f"Could not read page count: {exc}")
        return info

    # ----------------------------------------------------------
    # Extraction helpers
    # ----------------------------------------------------------

    def _extract_with_pdfplumber(self, file_path: str) -> str:
        """Extract text using pdfplumber (handles complex layouts well)."""
        pages_text = []
        try:
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        pages_text.append(page_text)
        except Exception as exc:
            logger.warning(f"pdfplumber error on '{file_path}': {exc}")
        return "\n\n".join(pages_text)

    def _extract_with_pypdf2(self, file_path: str) -> str:
        """Fallback extraction using PyPDF2."""
        pages_text = []
        try:
            with open(file_path, "rb") as fh:
                reader = PyPDF2.PdfReader(fh)
                for page in reader.pages:
                    text = page.extract_text()
                    if text:
                        pages_text.append(text)
        except Exception as exc:
            logger.warning(f"PyPDF2 error on '{file_path}': {exc}")
        return "\n\n".join(pages_text)

    # ----------------------------------------------------------
    # Text cleaning
    # ----------------------------------------------------------

    def _clean_text(self, text: str) -> str:
        """Remove noise and normalise whitespace."""
        # Remove null bytes
        text = text.replace("\x00", "")
        # Normalise line endings
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # Collapse runs of blank lines to a single blank line
        text = re.sub(r"\n{3,}", "\n\n", text)
        # Remove leading/trailing whitespace on each line
        lines = [line.strip() for line in text.split("\n")]
        text = "\n".join(lines)
        # Collapse excessive spaces (but keep single newlines)
        text = re.sub(r"[ \t]{2,}", " ", text)
        return text.strip()

    # ----------------------------------------------------------
    # Chunking
    # ----------------------------------------------------------

    def _split_into_chunks(self, text: str) -> List[str]:
        """
        Split text into overlapping chunks.
        Prefer splitting at paragraph or sentence boundaries when possible.
        """
        if len(text) <= self.chunk_size:
            return [text]

        chunks: List[str] = []
        start = 0

        while start < len(text):
            end = start + self.chunk_size

            if end >= len(text):
                # Last chunk — take whatever remains
                chunk = text[start:]
                if chunk.strip():
                    chunks.append(chunk.strip())
                break

            # Try to break at a paragraph boundary (\n\n)
            split_pos = text.rfind("\n\n", start, end)

            # Fall back to a single newline
            if split_pos == -1 or split_pos <= start:
                split_pos = text.rfind("\n", start, end)

            # Fall back to the last sentence-ending punctuation
            if split_pos == -1 or split_pos <= start:
                for punct in (". ", "? ", "! "):
                    pos = text.rfind(punct, start, end)
                    if pos > start:
                        split_pos = pos + len(punct) - 1
                        break

            # Hard split as last resort
            if split_pos == -1 or split_pos <= start:
                split_pos = end

            chunk = text[start:split_pos].strip()
            if chunk:
                chunks.append(chunk)

            # Move forward with overlap
            start = split_pos - self.chunk_overlap
            if start < 0:
                start = 0

        return chunks
