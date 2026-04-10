"""
shared/models.py
Data-classes used across all Python components of the system.
"""

from dataclasses import dataclass, field
from typing import List


@dataclass
class Chunk:
    """A piece of the book text assigned for translation."""
    chunk_id: int           # 0-based sequential ID
    total_chunks: int       # total number of chunks in this request
    text: str               # raw source text of this chunk
    source_lang: str = "fr"
    target_lang: str = "en"

    def to_dict(self) -> dict:
        return {
            "type": "CHUNK",
            "chunk_id": self.chunk_id,
            "total_chunks": self.total_chunks,
            "text": self.text,
            "source_lang": self.source_lang,
            "target_lang": self.target_lang,
        }

    @staticmethod
    def from_dict(d: dict) -> "Chunk":
        return Chunk(
            chunk_id=d["chunk_id"],
            total_chunks=d["total_chunks"],
            text=d["text"],
            source_lang=d.get("source_lang", "fr"),
            target_lang=d.get("target_lang", "en"),
        )


@dataclass
class TranslationResult:
    """A translated chunk returned by a slave worker."""
    chunk_id: int
    translated_text: str
    word_count: int
    status: str             # "done" | "error" | "timeout"
    worker_id: str = ""     # slave identifier
    thread_id: str = ""     # pthread ID or thread name

    def to_dict(self) -> dict:
        return {
            "type": "RESULT",
            "chunk_id": self.chunk_id,
            "translated_text": self.translated_text,
            "word_count": self.word_count,
            "status": self.status,
            "worker_id": self.worker_id,
            "thread_id": self.thread_id,
        }

    @staticmethod
    def from_dict(d: dict) -> "TranslationResult":
        return TranslationResult(
            chunk_id=d["chunk_id"],
            translated_text=d["translated_text"],
            word_count=d.get("word_count", 0),
            status=d.get("status", "done"),
            worker_id=d.get("worker_id", ""),
            thread_id=d.get("thread_id", ""),
        )
