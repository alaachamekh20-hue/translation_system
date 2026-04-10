#!/usr/bin/env python3
"""run_master.py — Start the Central Master Server."""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))
from master.server import run
run()
