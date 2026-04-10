# =============================================================================
# config.py — Shared configuration for the Distributed Book Translation System
# =============================================================================

MASTER_HOST = "127.0.0.1"

# Port the master listens on for CLIENT connections
MASTER_CLIENT_PORT = 5000

# Port the master listens on for SLAVE connections
MASTER_SLAVE_PORT = 5001

# Number of words per chunk sent to each slave thread
CHUNK_WORD_SIZE = 80

# Max time (seconds) to wait for all slaves to return translated chunks
SLAVE_TIMEOUT = 60
