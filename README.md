# Distributed Book Translation System

A distributed system where a **Client** sends a book to a **Central Master Server**, which splits it into chunks and dispatches them to **Slave Workers** written in C. Each slave translates its chunks using **POSIX pthreads** for true parallel execution, then returns the results to the master which merges, validates, and post-processes the final document.

---

## Architecture

```
Client (Python)
    │
    │  TRANSLATE_REQUEST (full book text)
    ▼
Master Server (Python)          ← port 5000 (clients)
    │                           ← port 5001 (slaves)
    │  splits into N chunks
    │  round-robin distribution
    ├──── chunk 0, 2 ──────────► Slave Worker 1 (C + pthreads)
    └──── chunk 1, 3 ──────────► Slave Worker 2 (C + pthreads)
                                      │ parallel pthreads
                                      │ calls Neural Gateway
    ◄─────────────────────────────────┘
    │
    │  coordinate: validate + reorder + merge
    │  post-process: terminology + punctuation cleanup
    │
▼
Client receives high-quality translation
```

---

## The Translation Engine (Architecture)

Instead of a simple word-map, this project uses a **Translation Gateway** architecture:
1.  **C Slave** (Parallel): Uses `libcurl` to make concurrent HTTP POST requests to a local gateway.
2.  **Gateway** (Python): A bridge (`master/mock_translate_api.py`) that uses **Google's Neural Translation Engine**.
3.  **Universal Support**: This means the system can translate **any text**, even complex literature, with real-world grammar and fluency.

---

## Project Structure

```
project_prog_par/
├── config.py                   # Shared constants (host, ports, chunk size)
├── run_master.py               # Entry point: start master server
├── run_client.py               # Entry point: translate a book
├── sample_book.txt             # Sample French book for testing
│
├── shared/
│   ├── protocol.py             # TCP framing: 4-byte length-prefix + JSON
│   └── models.py               # Chunk and TranslationResult dataclasses
│
├── master/
│   ├── server.py               # Main server (two listener threads)
│   ├── book_chunker.py         # Splits book text into word-bounded chunks
│   ├── distributor.py          # Assigns chunks to slaves, collects results
│   ├── coordinator.py          # Validates, reorders, merges chunks
│   └── postprocessor.py        # Editorial cleanup pass
│
└── slave/                      ← Written in C
    ├── worker.c                # Main slave loop (connect, register, translate)
    ├── translator.c / .h       # pthread entry point: FR→EN word substitution
    ├── protocol.c / .h         # C implementation of the framing protocol
    └── Makefile                # gcc -Wall -Wextra -pthread -O2
```

---

## Component Details

### Client (`client/client.py`)
- Reads a `.txt` book file
- Sends `TRANSLATE_REQUEST` JSON to master over TCP
- Waits for `TRANSLATE_RESPONSE` and prints the full output

### Master Server (`master/server.py`)
- **Two listener threads** run simultaneously:
  - Port **5000** — accepts client translation requests
  - Port **5001** — accepts slave worker registrations
- Per-client handler thread runs the full pipeline:
  1. Chunk the book
  2. Distribute to slaves
  3. Coordinate results
  4. Post-process
  5. Send response

### Book Chunker (`master/book_chunker.py`)
- Splits text into chunks of ~80 words (configurable in `config.py`)
- Preserves paragraph breaks using a `<<PARA>>` marker token
- Assigns sequential `chunk_id` starting at 0

### Distributor (`master/distributor.py`)
- Maintains a `SlaveRegistry` of connected slave sockets
- Assigns chunks **round-robin** across available slaves
- Spawns **one Python thread per slave** — each thread communicates sequentially with its slave (send chunk → wait for result → send next chunk)
- Parallelism: multiple slave threads run simultaneously

### Coordinator (`master/coordinator.py`)
Implements the validation and merge pipeline:
1. **Validate** — checks all chunk IDs 0…N-1 are present with `status == "done"`
2. **Reorder** — sorts results by `chunk_id` regardless of arrival order
3. **Merge** — joins text, restoring `<<PARA>>` markers as blank lines
4. **Boundary detection** — flags adjacent chunk pairs where a sentence appears cut
5. **Report** — outputs the structured `---REPORT---` block

### Post-Processor (`master/postprocessor.py`)
- Replaces residual French words with English equivalents
- Stitches orphaned sentence fragments at chunk boundaries
- Normalizes punctuation (em-dashes, typographic quotes)
- Flags short suspicious paragraphs for human review
- Outputs the `---EDITOR NOTE---` block

### Slave Worker (`slave/worker.c`) — **C + pthreads**
- Connects to master on port 5001
- Sends `REGISTER` message with `hostname-pid` as ID
- Main loop:
  1. `recv_msg()` — receive a `CHUNK` JSON message
  2. `pthread_create()` — spawn a thread running `translate_thread()`
  3. `pthread_join()` — collect translation result
  4. `send_msg()` — return `RESULT` JSON to master
- Each thread logs its `pthread_self()` ID

### Translator (`slave/translator.c`)
- `translate_word_by_word()` — token-by-token FR→EN substitution (~70 word pairs)
- Preserves original punctuation attached to tokens
- Preserves leading capitalisation
- Prefixes each translated chunk with `[FR->EN]`

### Protocol (`slave/protocol.c` + `shared/protocol.py`)
Both C and Python implementations share the same wire format:
```
[4 bytes big-endian unsigned int: payload length][JSON payload UTF-8]
```

---

## Configuration (`config.py`)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `MASTER_HOST` | `127.0.0.1` | IP the master binds to |
| `MASTER_CLIENT_PORT` | `5000` | Port for client connections |
| `MASTER_SLAVE_PORT` | `5001` | Port for slave connections |
| `CHUNK_WORD_SIZE` | `80` | Words per chunk |
| `SLAVE_TIMEOUT` | `60` | Seconds to wait for slave results |

---

## How to Run

### 1. Build the C Slave
```bash
cd slave
make
```

### 2. Terminal 1 — Start Master
```bash
cd /home/aladdin/project_prog_par
python3 run_master.py
```

### 3. Terminal 2 — Start Slave Worker(s)
```bash
cd /home/aladdin/project_prog_par/slave
./slave_worker --threads 4
```
Run in additional terminals to add more workers (each gets its own chunks).

### 4. Terminal 3 — Send a Book
```bash
cd /home/aladdin/project_prog_par
python3 run_client.py sample_book.txt
```

### Stop all processes
```bash
pkill -f "run_master.py"; pkill -f "slave_worker"
```

---

## Output Format

The client prints:

```
══════════════════════════════════════════════════════
  TRANSLATION COMPLETE  (N chunks processed)
══════════════════════════════════════════════════════

[Merged translated document]

---REPORT---
Total chunks: N
Missing chunks: none | [list]
Bad-status chunks: none | [list]
Boundary issues detected: none | [chunk pairs]
Total word count: NNN
Status: READY_FOR_POSTPROCESS | INCOMPLETE
---END REPORT---

---EDITOR NOTE---
Changes made:
- [list of changes applied]
Flagged for human review:
- [suspicious passages or "None"]
---END NOTE---
```

---

## Extending the System

- **Real translation API**: Replace `translate_word_by_word()` in `slave/translator.c` with an HTTP call to LibreTranslate or DeepL
- **More slaves**: Simply run more `./slave_worker` instances — the master auto-detects them via the registry
- **Larger books**: Adjust `CHUNK_WORD_SIZE` in `config.py` (smaller = more parallelism, larger = less overhead)
- **Persistent slaves**: The slave connection stays open across multiple client requests — no need to restart
