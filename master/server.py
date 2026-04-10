"""
master/server.py
Central Master Server — two listening threads:
  - CLIENT thread  (MASTER_CLIENT_PORT): accepts book translation requests
  - SLAVE thread   (MASTER_SLAVE_PORT):  accepts slave worker registrations

Flow per client request:
  1. Receive TRANSLATE_REQUEST
  2. Chunk the book
  3. Distribute chunks to available slaves (via distributor)
  4. Run coordinator (validate / reorder / merge)
  5. Run postprocessor
  6. Return TRANSLATE_RESPONSE to client
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import socket
import threading
import logging

from shared.protocol import send_msg, recv_msg
from master.book_chunker import chunk_book
from master.distributor import SlaveRegistry, distribute
from master.coordinator import coordinate
from master.postprocessor import postprocess
from config import MASTER_HOST, MASTER_CLIENT_PORT, MASTER_SLAVE_PORT

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("master.server")

# Shared slave registry (thread-safe)
registry = SlaveRegistry()


# ── Slave listener ───────────────────────────────────────────────────────────

def _handle_slave(conn: socket.socket, addr: tuple) -> None:
    """Handle a single slave connection for its entire lifetime."""
    slave_id = None
    try:
        # First message must be a REGISTER
        msg = recv_msg(conn)
        if msg.get("type") != "REGISTER":
            logger.warning(f"[SLAVE HANDLER] Unexpected first message from {addr}: {msg}")
            conn.close()
            return

        slave_id = msg["slave_id"]
        registry.register(slave_id, conn)
        logger.info(f"[MASTER] Slave connected: {slave_id} from {addr}")

        # Keep connection open; distributor uses this socket directly
        # Block here so the thread is kept alive while the slave is registered
        # The distributor sends/receives through this socket in its own threads
        # We just wait for a disconnect signal
        threading.Event().wait()   # block forever; socket stays open for distributor

    except ConnectionError:
        logger.info(f"[MASTER] Slave disconnected: {slave_id or addr}")
    except Exception as e:
        logger.error(f"[MASTER] Slave handler error ({slave_id}): {e}")
    finally:
        if slave_id:
            registry.unregister(slave_id)
        try:
            conn.close()
        except Exception:
            pass


def slave_listener() -> None:
    """Listen for incoming slave worker connections."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((MASTER_HOST, MASTER_SLAVE_PORT))
    srv.listen(10)
    logger.info(f"[MASTER] Listening for slaves on {MASTER_HOST}:{MASTER_SLAVE_PORT}")

    while True:
        conn, addr = srv.accept()
        t = threading.Thread(target=_handle_slave, args=(conn, addr), daemon=True)
        t.start()


# ── Client listener ──────────────────────────────────────────────────────────

def _handle_client(conn: socket.socket, addr: tuple) -> None:
    """Handle a single client translation request."""
    logger.info(f"[MASTER] Client connected from {addr}")
    try:
        msg = recv_msg(conn)
        if msg.get("type") != "TRANSLATE_REQUEST":
            logger.warning(f"[CLIENT HANDLER] Unexpected message: {msg.get('type')}")
            conn.close()
            return

        book_text = msg["book"]
        src = msg.get("source_lang", "fr")
        tgt = msg.get("target_lang", "en")
        logger.info(f"[MASTER] Received book ({len(book_text)} chars), src={src}, tgt={tgt}")

        # Wait for at least one slave
        if registry.count() == 0:
            logger.warning("[MASTER] No slaves registered. Waiting is not implemented — rejecting.")
            send_msg(conn, {"type": "ERROR", "message": "No slave workers available"})
            return

        # --- Step 1: Chunk ---
        chunks = chunk_book(book_text, source_lang=src, target_lang=tgt)
        logger.info(f"[MASTER] Book split into {len(chunks)} chunks")

        # --- Step 2: Distribute ---
        results = distribute(chunks, registry)

        # --- Step 3: Coordinate ---
        merged_text, report = coordinate(results)

        # --- Step 4: Post-process ---
        final_text, editor_note = postprocess(merged_text)

        full_output = final_text + "\n" + report + editor_note

        send_msg(conn, {
            "type": "TRANSLATE_RESPONSE",
            "translated_book": full_output,
            "num_chunks": len(chunks),
        })
        logger.info(f"[MASTER] Translation complete, sent response to {addr}")

    except ConnectionError:
        logger.info(f"[MASTER] Client disconnected: {addr}")
    except Exception as e:
        logger.exception(f"[MASTER] Client handler error: {e}")
        try:
            send_msg(conn, {"type": "ERROR", "message": str(e)})
        except Exception:
            pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def client_listener() -> None:
    """Listen for incoming client translation requests."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((MASTER_HOST, MASTER_CLIENT_PORT))
    srv.listen(5)
    logger.info(f"[MASTER] Listening for clients on {MASTER_HOST}:{MASTER_CLIENT_PORT}")

    while True:
        conn, addr = srv.accept()
        t = threading.Thread(target=_handle_client, args=(conn, addr), daemon=True)
        t.start()


# ── Entry ────────────────────────────────────────────────────────────────────

def run() -> None:
    logger.info("=" * 60)
    logger.info("  Distributed Book Translation — MASTER SERVER")
    logger.info("=" * 60)

    slave_thread = threading.Thread(target=slave_listener, daemon=True, name="slave-listener")
    client_thread = threading.Thread(target=client_listener, daemon=True, name="client-listener")

    slave_thread.start()
    client_thread.start()

    logger.info("[MASTER] Both listeners running. Press Ctrl+C to stop.")
    try:
        slave_thread.join()
        client_thread.join()
    except KeyboardInterrupt:
        logger.info("[MASTER] Shutting down.")


if __name__ == "__main__":
    run()
