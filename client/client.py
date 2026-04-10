"""
client/client.py
Distributed Book Translation System — CLIENT

Usage:
    python run_client.py <path_to_book.txt>

Reads the book file, sends a TRANSLATE_REQUEST to the master,
and prints the full translated document with the coordinator report
and editor note.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import socket
import logging

from shared.protocol import send_msg, recv_msg
from config import MASTER_HOST, MASTER_CLIENT_PORT

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("client")


def translate_book(filepath: str) -> None:
    if not os.path.isfile(filepath):
        print(f"[CLIENT] Error: file not found: {filepath}")
        sys.exit(1)

    with open(filepath, "r", encoding="utf-8") as f:
        book_text = f.read()

    logger.info(f"[CLIENT] Book loaded: {filepath} ({len(book_text)} chars)")

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((MASTER_HOST, MASTER_CLIENT_PORT))
        logger.info(f"[CLIENT] Connected to master at {MASTER_HOST}:{MASTER_CLIENT_PORT}")

        # Send translation request
        send_msg(sock, {
            "type": "TRANSLATE_REQUEST",
            "book": book_text,
            "source_lang": "fr",
            "target_lang": "en",
        })
        logger.info("[CLIENT] Request sent. Waiting for translation...")

        # Wait for response
        response = recv_msg(sock)

        if response.get("type") == "ERROR":
            print(f"\n[CLIENT] Server error: {response.get('message')}")
            return

        if response.get("type") == "TRANSLATE_RESPONSE":
            num_chunks = response.get("num_chunks", "?")
            translated = response.get("translated_book", "")
            print("\n" + "═" * 70)
            print(f"  TRANSLATION COMPLETE  ({num_chunks} chunks processed)")
            print("═" * 70 + "\n")
            print(translated)
            print("\n" + "═" * 70)
        else:
            print(f"[CLIENT] Unexpected response type: {response.get('type')}")

    except ConnectionRefusedError:
        print(f"[CLIENT] Could not connect to master at {MASTER_HOST}:{MASTER_CLIENT_PORT}")
        print("[CLIENT] Make sure the master server is running first.")
    except Exception as e:
        logger.exception(f"[CLIENT] Error: {e}")
    finally:
        sock.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python run_client.py <path_to_book.txt>")
        sys.exit(1)
    translate_book(sys.argv[1])
