"""
master/distributor.py
Manages the registry of connected slave workers and distributes
chunks to them in a round-robin fashion, collecting results via threads.

KEY DESIGN: one thread per slave — each thread sends its assigned
chunks SEQUENTIALLY to that slave and collects responses one by one.
This avoids concurrent reads/writes on the same socket (which would
corrupt the length-prefixed framing).

Parallelism is achieved across multiple slaves, not within one slave.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import threading
import logging
from typing import List, Dict, Optional

from shared.models import Chunk, TranslationResult
from shared.protocol import send_msg, recv_msg
from config import SLAVE_TIMEOUT

logger = logging.getLogger("master.distributor")


class SlaveRegistry:
    """Thread-safe registry of connected slave sockets."""

    def __init__(self):
        self._lock = threading.Lock()
        self._slaves: Dict[str, object] = {}   # slave_id -> socket

    def register(self, slave_id: str, sock) -> None:
        with self._lock:
            self._slaves[slave_id] = sock
            logger.info(f"[REGISTRY] Slave registered: {slave_id}")

    def unregister(self, slave_id: str) -> None:
        with self._lock:
            self._slaves.pop(slave_id, None)
            logger.info(f"[REGISTRY] Slave unregistered: {slave_id}")

    def get_slaves(self) -> List[tuple]:
        """Return a snapshot list of (slave_id, socket) pairs."""
        with self._lock:
            return list(self._slaves.items())

    def count(self) -> int:
        with self._lock:
            return len(self._slaves)


def distribute(chunks: List[Chunk], registry: SlaveRegistry) -> List[TranslationResult]:
    """
    Distribute chunks to slaves using round-robin assignment.
    One thread per slave, each communicating sequentially with its slave.
    """
    slaves = registry.get_slaves()
    if not slaves:
        logger.error("[DISTRIBUTOR] No slaves available!")
        return [TranslationResult(c.chunk_id, "", 0, "error") for c in chunks]

    # Assign chunks round-robin per slave
    slave_chunks: Dict[str, List[Chunk]] = {sid: [] for sid, _ in slaves}
    for i, chunk in enumerate(chunks):
        slave_id, _ = slaves[i % len(slaves)]
        slave_chunks[slave_id].append(chunk)
        logger.info(f"[DISTRIBUTOR] chunk_id={chunk.chunk_id} -> slave={slave_id}")

    results: Dict[int, Optional[TranslationResult]] = {}
    results_lock = threading.Lock()
    threads = []

    # One thread per slave — sequential comms within each thread
    for slave_id, slave_sock in slaves:
        assigned = slave_chunks[slave_id]
        if not assigned:
            continue
        t = threading.Thread(
            target=_slave_session,
            args=(assigned, slave_id, slave_sock, results, results_lock),
            name=f"slave-{slave_id}",
            daemon=True,
        )
        threads.append(t)
        t.start()

    for t in threads:
        t.join(timeout=SLAVE_TIMEOUT)

    # Fill timeouts for any chunk that never returned
    final: List[TranslationResult] = []
    for chunk in chunks:
        r = results.get(chunk.chunk_id)
        if r is None:
            logger.warning(f"[DISTRIBUTOR] chunk_id={chunk.chunk_id} TIMED OUT")
            r = TranslationResult(chunk.chunk_id, "", 0, "timeout")
        final.append(r)

    return final


def _slave_session(
    chunks: List[Chunk],
    slave_id: str,
    slave_sock,
    results: dict,
    lock: threading.Lock,
) -> None:
    """
    Send each chunk to a slave and wait for its result before sending the next.
    This serializes socket access for a single slave, avoiding framing corruption.
    """
    for chunk in chunks:
        try:
            send_msg(slave_sock, chunk.to_dict())
            raw = recv_msg(slave_sock)
            result = TranslationResult.from_dict(raw)
            with lock:
                results[chunk.chunk_id] = result
            logger.info(
                f"[DISTRIBUTOR] chunk_id={chunk.chunk_id} <- slave={slave_id} "
                f"thread={result.thread_id} status={result.status} words={result.word_count}"
            )
        except Exception as e:
            logger.error(
                f"[DISTRIBUTOR] chunk_id={chunk.chunk_id} slave={slave_id} error: {e}"
            )
            with lock:
                results[chunk.chunk_id] = TranslationResult(chunk.chunk_id, "", 0, "error")
