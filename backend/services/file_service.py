"""Document loading + text splitting via LangChain.

Used ONLY for ingesting raw project knowledge (PDF, DOCX, TXT, MD) during Mode 1
kickoff. Falls back to lightweight built-in parsers when a specific LangChain
loader / dependency is unavailable so uploads never hard-fail.
"""
from __future__ import annotations

import os
from typing import Any

from utils.logger import get_logger

log = get_logger("file_service")


class FileService:
    def __init__(self):
        self._splitter = self._build_splitter()

    def _build_splitter(self):
        try:
            from langchain_text_splitters import RecursiveCharacterTextSplitter  # type: ignore

            return RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=200)
        except Exception:
            try:
                from langchain.text_splitter import RecursiveCharacterTextSplitter  # type: ignore

                return RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=200)
            except Exception:
                return None

    # --------------------------------------------------------------- loaders
    def load_file(self, path: str) -> str:
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".pdf":
                return self._load_pdf(path)
            if ext in {".docx", ".doc"}:
                return self._load_docx(path)
            return self._load_text(path)
        except Exception as exc:
            log.error("load_file(%s) failed: %s", path, exc)
            return self._load_text(path)

    def _load_pdf(self, path: str) -> str:
        try:
            from langchain_community.document_loaders import PyPDFLoader  # type: ignore

            docs = PyPDFLoader(path).load()
            return "\n\n".join(d.page_content for d in docs)
        except Exception:
            try:
                from pypdf import PdfReader  # type: ignore

                reader = PdfReader(path)
                return "\n\n".join((p.extract_text() or "") for p in reader.pages)
            except Exception as exc:
                log.warning("PDF parse fallback failed: %s", exc)
                return ""

    def _load_docx(self, path: str) -> str:
        try:
            from langchain_community.document_loaders import Docx2txtLoader  # type: ignore

            docs = Docx2txtLoader(path).load()
            return "\n\n".join(d.page_content for d in docs)
        except Exception:
            try:
                import docx  # type: ignore

                d = docx.Document(path)
                return "\n".join(p.text for p in d.paragraphs)
            except Exception as exc:
                log.warning("DOCX parse fallback failed: %s", exc)
                return ""

    def _load_text(self, path: str) -> str:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read()

    def load_text(self, content: str) -> str:
        return content

    def split(self, text: str) -> list[str]:
        if self._splitter is not None:
            try:
                return self._splitter.split_text(text)
            except Exception:
                pass
        # naive fallback splitter
        chunk, out, size = [], [], 0
        for para in text.split("\n\n"):
            chunk.append(para)
            size += len(para)
            if size > 1500:
                out.append("\n\n".join(chunk))
                chunk, size = [], 0
        if chunk:
            out.append("\n\n".join(chunk))
        return out or [text]

    def load_many(self, sources: list[dict[str, Any]]) -> str:
        """sources: [{name, content?} | {name, path?}] → concatenated annotated text."""
        parts = []
        for src in sources:
            name = src.get("name", "source")
            if src.get("path"):
                body = self.load_file(src["path"])
            else:
                body = src.get("content", "")
            parts.append(f"===== SOURCE: {name} =====\n{body}")
        return "\n\n".join(parts)


_file_singleton: FileService | None = None


def get_file_service() -> FileService:
    global _file_singleton
    if _file_singleton is None:
        _file_singleton = FileService()
    return _file_singleton
