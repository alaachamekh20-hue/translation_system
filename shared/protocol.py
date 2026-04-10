"""
shared/protocol.py
Length-prefixed JSON framing over a raw TCP socket.
Format: [4-byte big-endian length][JSON payload (UTF-8)]
"""

import socket
import struct
import json


def send_msg(sock: socket.socket, data: dict) -> None:
    """Serialize `data` to JSON and send with a 4-byte length header."""
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    header = struct.pack(">I", len(payload))   # big-endian unsigned int
    sock.sendall(header + payload)


def recv_msg(sock: socket.socket) -> dict:
    """
    Block until a full message is received.
    Reads the 4-byte length header first, then reads the payload.
    Returns the deserialized dict, or raises ConnectionError on EOF.
    """
    header = _recv_exact(sock, 4)
    if not header:
        raise ConnectionError("Connection closed by peer (header missing)")
    msg_len = struct.unpack(">I", header)[0]
    payload = _recv_exact(sock, msg_len)
    if not payload:
        raise ConnectionError("Connection closed by peer (payload truncated)")
    return json.loads(payload.decode("utf-8"))


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    """Read exactly n bytes from socket, or return b'' on clean close."""
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return b""
        buf += chunk
    return buf
