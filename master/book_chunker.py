"""
master/book_chunker.py
Splits a book's raw text into Chunk objects of ~CHUNK_WORD_SIZE words each.
Paragraph/section boundaries are preserved as markers.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from typing import List
from shared.models import Chunk
from config import CHUNK_WORD_SIZE


def chunk_book(text: str, words_per_chunk: int = CHUNK_WORD_SIZE,
               source_lang: str = "fr", target_lang: str = "en") -> List[Chunk]:
    """
    Split `text` into Chunk objects with sequential chunk_ids.
    Paragraph breaks (\n\n) are preserved by injecting a marker token
    so the coordinator can restore them after merging.
    """
    # Normalise line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Replace paragraph breaks with a special token
    PARA_MARKER = "<<PARA>>"
    text = text.replace("\n\n", f" {PARA_MARKER} ")

    words = text.split()
    chunks: List[Chunk] = []
    total = -1  # will be patched after we know the count

    raw_chunks: List[str] = []
    for i in range(0, len(words), words_per_chunk):
        raw_chunks.append(" ".join(words[i : i + words_per_chunk]))

    total = len(raw_chunks)
    for idx, raw in enumerate(raw_chunks):
        chunks.append(Chunk(
            chunk_id=idx,
            total_chunks=total,
            text=raw,
            source_lang=source_lang,
            target_lang=target_lang,
        ))

    return chunks
