#!/usr/bin/env python3
"""run_client.py — Send a book for translation."""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))
from client.client import translate_book

if len(sys.argv) < 2:
    print("Usage: python run_client.py <path_to_book.txt>")
    sys.exit(1)

translate_book(sys.argv[1])
