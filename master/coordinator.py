"""
master/coordinator.py
Central Coordinator:
  1. Validate chunk completeness (chunk_id 0..N-1, status=="done")
  2. Re-order chunks by chunk_id
  3. Merge into a single document (restoring paragraph breaks)
  4. Detect boundary issues between adjacent chunks
  5. Return merged text + formatted ---REPORT--- block
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import logging
from typing import List, Tuple

from shared.models import TranslationResult

logger = logging.getLogger("master.coordinator")

PARA_MARKER = "<<PARA>>"


def coordinate(results: List[TranslationResult]) -> Tuple[str, str]:
    """
    Run the full coordination pipeline on a list of TranslationResult.

    Returns:
        merged_text  — the ordered, merged translated document
        report       — the ---REPORT--- block string
    """
    n = results[0].total_chunks if results and hasattr(results[0], "total_chunks") else len(results)
    # Patch total_chunks if attribute missing (older result objects)
    n = max((r.chunk_id for r in results), default=-1) + 1

    # --- Step 1: Validate ---
    result_map = {r.chunk_id: r for r in results}
    missing = []
    bad_status = []
    for i in range(n):
        if i not in result_map:
            missing.append(i)
        elif result_map[i].status != "done":
            bad_status.append((i, result_map[i].status))

    if missing:
        logger.warning(f"[COORDINATOR] Missing chunks: {missing}")
    if bad_status:
        logger.warning(f"[COORDINATOR] Bad status chunks: {bad_status}")

    # --- Step 2: Reorder ---
    ordered = sorted(result_map.values(), key=lambda r: r.chunk_id)

    # --- Step 3: Merge ---
    merged_text = _merge(ordered)

    # --- Step 4: Boundary detection ---
    boundary_issues = _detect_boundaries(ordered)

    # --- Step 5: Build report ---
    total_words = sum(r.word_count for r in ordered)
    missing_str = str(missing) if missing else "none"
    bad_ids = [i for i, _ in bad_status] + missing
    boundary_str = str(boundary_issues) if boundary_issues else "none"

    status_str = "READY_FOR_POSTPROCESS" if not missing and not bad_status else "INCOMPLETE"

    report = (
        "\n---REPORT---\n"
        f"Total chunks: {n}\n"
        f"Missing chunks: {missing_str}\n"
        f"Bad-status chunks: {str(bad_ids) if bad_ids else 'none'}\n"
        f"Boundary issues detected: {boundary_str}\n"
        f"Total word count: {total_words}\n"
        f"Status: {status_str}\n"
        "---END REPORT---\n"
    )

    return merged_text, report


def _merge(ordered: List[TranslationResult]) -> str:
    """Join translated chunks, restoring paragraph markers as blank lines."""
    parts = []
    for r in ordered:
        text = r.translated_text
        # Restore paragraph breaks
        text = text.replace(PARA_MARKER, "\n\n")
        parts.append(text.strip())
    return "\n\n".join(parts)


def _detect_boundaries(ordered: List[TranslationResult]) -> List[str]:
    """
    Flag pairs of adjacent chunks where:
    - Chunk N does not end with terminal punctuation (. ! ? : " »)
    - Or chunk N+1 starts with a lowercase letter (mid-sentence break)
    """
    TERMINAL = set(".!?:\"»")
    issues = []
    for i in range(len(ordered) - 1):
        curr = ordered[i].translated_text.rstrip()
        nxt = ordered[i + 1].translated_text.lstrip()

        ends_abruptly = curr and curr[-1] not in TERMINAL
        starts_lowercase = nxt and nxt[0].islower()

        if ends_abruptly or starts_lowercase:
            issues.append(f"chunks {ordered[i].chunk_id}→{ordered[i+1].chunk_id}")
            logger.debug(
                f"[COORDINATOR] Boundary issue between chunk "
                f"{ordered[i].chunk_id} and {ordered[i+1].chunk_id}"
            )

    return issues
