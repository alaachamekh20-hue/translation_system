"""
master/postprocessor.py
Editorial post-processing pass on the merged translated document.
Applies terminology consistency, boundary stitching, punctuation
normalization, and produces an ---EDITOR NOTE--- block.
"""

import re
import logging
from typing import Tuple, List

logger = logging.getLogger("master.postprocessor")

# ---------------------------------------------------------------------------
# FR→EN calque / consistency fixes (extendable)
# ---------------------------------------------------------------------------
TERMINOLOGY_MAP = {
    # French words that might slip through alongside the translation
    r"\ble\b": "the",
    r"\bla\b": "the",
    r"\bun\b": "a",
    r"\bune\b": "a",
    r"\bet\b": "and",
    r"\best\b": "is",
    r"\bpour\b": "for",
    r"\bavec\b": "with",
    r"\bdans\b": "in",
    r"\bque\b": "that",
    r"\bqui\b": "who",
    r"\bdes\b": "of the",
    r"\bdu\b": "of the",
    r"\bau\b": "at the",
    r"\baux\b": "to the",
    r"\bsur\b": "on",
    r"\bpar\b": "by",
    r"\bces\b": "these",
    r"\bcette\b": "this",
    r"\bcet\b": "this",
}

# Punctuation normalization
PUNCT_RULES = [
    # Straight double quotes → typographic
    (r'"([^"]*)"', r'"\1"'),
    # Double dash → em-dash
    (r'--', '—'),
    # Space before colon/semicolon (French style) → no space (English)
    (r'\s+([;:])', r'\1'),
    # Repeated spaces
    (r'  +', ' '),
]


def postprocess(merged_text: str) -> Tuple[str, str]:
    """
    Run the full editorial pipeline on the merged document.

    Returns:
        cleaned_text — the post-processed document
        editor_note  — the ---EDITOR NOTE--- block
    """
    changes: List[str] = []

    cleaned = merged_text

    # 1. Terminology consistency
    original = cleaned
    for pattern, replacement in TERMINOLOGY_MAP.items():
        cleaned = re.sub(pattern, replacement, cleaned, flags=re.IGNORECASE)
    if cleaned != original:
        changes.append("Residual French vocabulary replaced with English equivalents")

    # 2. Chunk boundary stitching
    # If two paragraphs join with a lowercase continuation word, stitch them
    original = cleaned
    cleaned = re.sub(r'(\w)\n\n([a-z])', r'\1 \2', cleaned)
    if cleaned != original:
        changes.append("Chunk boundary stitching: merged orphaned sentence fragments")

    # 3. Punctuation normalization
    original = cleaned
    for pattern, replacement in PUNCT_RULES:
        cleaned = re.sub(pattern, replacement, cleaned)
    if cleaned != original:
        changes.append("Punctuation normalization: em-dashes, typographic quotes, space before colon removed")

    # 4. Remove paragraph marker artifact if any survived
    original = cleaned
    cleaned = cleaned.replace("<<PARA>>", "\n\n")
    if cleaned != original:
        changes.append("Paragraph marker artifacts removed")

    # 5. Strip trailing whitespace per line
    cleaned = "\n".join(line.rstrip() for line in cleaned.splitlines())

    # Flagged passages (heuristic: very short paragraphs suggest fragment)
    flagged = _flag_fragments(cleaned)

    changes_str = "\n".join(f"- {c}" for c in changes) if changes else "- None"
    flagged_str = "\n".join(f"- {f}" for f in flagged) if flagged else "- None"

    editor_note = (
        "\n---EDITOR NOTE---\n"
        f"Changes made:\n{changes_str}\n"
        f"Flagged for human review:\n{flagged_str}\n"
        "---END NOTE---\n"
    )

    return cleaned, editor_note


def _flag_fragments(text: str) -> List[str]:
    """Return a list of paragraphs that look like incomplete fragments."""
    fragments = []
    for para in text.split("\n\n"):
        para = para.strip()
        if para and len(para.split()) < 4 and not para.endswith("."):
            snippet = para[:60].replace("\n", " ")
            fragments.append(f'Short/incomplete paragraph: "{snippet}…"')
    return fragments
