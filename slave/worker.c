/*
 * slave/worker.c
 * ─────────────────────────────────────────────────────────────────────────
 * Distributed Book Translation System — SLAVE WORKER (C + pthreads)
 *
 * Usage:
 *   ./slave_worker [--host <ip>] [--port <port>] [--threads <N>]
 *
 * Connects to the master server, registers itself, then enters a loop:
 *   1. recv_msg()  → parse JSON chunk
 *   2. Spawn a pthread with translate_thread()
 *   3. pthread_join() to collect result
 *   4. send_msg() result JSON back to master
 *
 * Multiple chunks can be dispatched by the master in rapid succession;
 * each chunk gets its own pthread (up to MAX_CONCURRENT threads).
 * ─────────────────────────────────────────────────────────────────────────
 */

#include "protocol.h"
#include "translator.h"
#include <curl/curl.h>

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <unistd.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <signal.h>
#include <errno.h>

/* ── defaults (overridable via CLI) ─────────────────────────────────────── */
#define DEFAULT_HOST       "127.0.0.1"
#define DEFAULT_PORT       5001
#define DEFAULT_THREADS    4
#define MAX_CONCURRENT     64   /* max simultaneous pthread translations */

/* ── simple JSON helpers (no external library) ───────────────────────────── */

/** Extract a string field from a flat JSON object. Returns 1 on success. */
static int json_get_str(const char *json, const char *key,
                        char *out, size_t out_size)
{
    /* Build search pattern: "key": " */
    char search[256];
    snprintf(search, sizeof(search), "\"%s\":", key);
    const char *p = strstr(json, search);
    if (!p) return 0;
    p += strlen(search);
    while (*p == ' ') p++;
    if (*p != '"') return 0;
    p++;  /* skip opening quote */
    size_t i = 0;
    while (*p && *p != '"' && i < out_size - 1) {
        /* Handle basic unicode escape passthrough */
        if (*p == '\\' && *(p+1)) {
            p++;  /* skip backslash, copy next char raw */
        }
        out[i++] = *p++;
    }
    out[i] = '\0';
    return 1;
}

/** Extract an integer field from a flat JSON object. Returns 1 on success. */
static int json_get_int(const char *json, const char *key, int *out) {
    char search[256];
    snprintf(search, sizeof(search), "\"%s\":", key);
    const char *p = strstr(json, search);
    if (!p) return 0;
    p += strlen(search);
    while (*p == ' ') p++;
    *out = atoi(p);
    return 1;
}

/** Build a RESULT JSON string. */
static void build_result_json(char *buf, size_t buf_size,
                              int chunk_id,
                              const char *translated_text,
                              int word_count,
                              const char *worker_id,
                              const char *thread_id)
{
    /* Escape double-quotes and backslashes in translated_text */
    char escaped[MAX_CHUNK_SIZE * 2];
    size_t ei = 0;
    for (size_t i = 0; translated_text[i] && ei < sizeof(escaped) - 2; i++) {
        char c = translated_text[i];
        if (c == '"' || c == '\\') escaped[ei++] = '\\';
        else if (c == '\n')        { escaped[ei++] = '\\'; escaped[ei++] = 'n'; continue; }
        else if (c == '\r')        { continue; }   /* strip CR */
        escaped[ei++] = c;
    }
    escaped[ei] = '\0';

    snprintf(buf, buf_size,
             "{\"type\":\"RESULT\","
             "\"chunk_id\":%d,"
             "\"translated_text\":\"%s\","
             "\"word_count\":%d,"
             "\"status\":\"done\","
             "\"worker_id\":\"%s\","
             "\"thread_id\":\"%s\"}",
             chunk_id, escaped, word_count, worker_id, thread_id);
}

/* ── connection ─────────────────────────────────────────────────────────── */

static int connect_to_master(const char *host, int port) {
    int sockfd = socket(AF_INET, SOCK_STREAM, 0);
    if (sockfd < 0) { perror("socket"); return -1; }

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family      = AF_INET;
    addr.sin_port        = htons((uint16_t)port);

    if (inet_pton(AF_INET, host, &addr.sin_addr) <= 0) {
        fprintf(stderr, "Invalid address: %s\n", host);
        close(sockfd);
        return -1;
    }

    if (connect(sockfd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("connect");
        close(sockfd);
        return -1;
    }
    return sockfd;
}

/* ── main ───────────────────────────────────────────────────────────────── */

int main(int argc, char *argv[]) {
    /* Ignore SIGPIPE (handle broken pipe via error codes) */
    signal(SIGPIPE, SIG_IGN);

    /* Initialize libcurl globally */
    curl_global_init(CURL_GLOBAL_ALL);

    char host[64]  = DEFAULT_HOST;
    int  port      = DEFAULT_PORT;
    int  max_threads = DEFAULT_THREADS;  /* informational; each chunk = 1 thread */

    /* Parse CLI args */
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--host") == 0 && i + 1 < argc)
            strncpy(host, argv[++i], sizeof(host) - 1);
        else if (strcmp(argv[i], "--port") == 0 && i + 1 < argc)
            port = atoi(argv[++i]);
        else if (strcmp(argv[i], "--threads") == 0 && i + 1 < argc)
            max_threads = atoi(argv[++i]);
    }

    /* Build slave_id: hostname-pid */
    char hostname[128] = "unknown";
    gethostname(hostname, sizeof(hostname));
    char slave_id[200];
    snprintf(slave_id, sizeof(slave_id), "%s-%d", hostname, (int)getpid());

    printf("╔══════════════════════════════════════════════════╗\n");
    printf("║   Book Translation — SLAVE WORKER (C/pthreads)  ║\n");
    printf("╚══════════════════════════════════════════════════╝\n");
    printf("[SLAVE] ID        : %s\n", slave_id);
    printf("[SLAVE] Master    : %s:%d\n", host, port);
    printf("[SLAVE] Max threads (info): %d\n", max_threads);

    /* Connect */
    int sockfd = connect_to_master(host, port);
    if (sockfd < 0) {
        fprintf(stderr, "[SLAVE] Failed to connect to master.\n");
        return 1;
    }
    printf("[SLAVE] Connected to master.\n");

    /* Register */
    char reg_json[512];
    snprintf(reg_json, sizeof(reg_json),
             "{\"type\":\"REGISTER\",\"slave_id\":\"%s\"}", slave_id);
    if (send_msg(sockfd, reg_json) < 0) {
        fprintf(stderr, "[SLAVE] Registration failed.\n");
        close(sockfd);
        return 1;
    }
    printf("[SLAVE] Registered with master. Waiting for chunks...\n\n");
    fflush(stdout);

    /* ── Main translation loop ───────────────────────────────────────────── */
    static char msg_buf[MAX_MSG_SIZE];
    pthread_t   threads[MAX_CONCURRENT];
    int         active = 0;   /* number of pending joins */

    while (1) {
        /* Receive next message from master */
        int n = recv_msg(sockfd, msg_buf, sizeof(msg_buf));
        if (n < 0) {
            printf("[SLAVE] Master closed connection or error. Exiting.\n");
            break;
        }

        /* Parse type field */
        char msg_type[32] = {0};
        json_get_str(msg_buf, "type", msg_type, sizeof(msg_type));

        if (strcmp(msg_type, "CHUNK") != 0) {
            printf("[SLAVE] Unknown message type '%s', skipping.\n", msg_type);
            continue;
        }

        /* Parse chunk fields */
        ChunkTask *task = (ChunkTask *)calloc(1, sizeof(ChunkTask));
        if (!task) { fprintf(stderr, "[SLAVE] Out of memory\n"); break; }

        json_get_int(msg_buf, "chunk_id",    &task->chunk_id);
        json_get_str(msg_buf, "text",        task->text, MAX_CHUNK_SIZE);

        printf("[SLAVE] Received chunk_id=%d  (%d chars)\n",
               task->chunk_id, (int)strlen(task->text));
        fflush(stdout);

        /* Spawn a pthread for this chunk */
        pthread_t tid;
        int rc = pthread_create(&tid, NULL, translate_thread, (void *)task);
        if (rc != 0) {
            fprintf(stderr, "[SLAVE] pthread_create failed: %d\n", rc);
            free(task);
            continue;
        }

        /* Store so we can join later */
        if (active < MAX_CONCURRENT) {
            threads[active] = tid;
            active++;
        }

        /* Collect completed threads (join all pending) */
        for (int i = 0; i < active; i++) {
            void *ret = NULL;
            pthread_join(threads[i], &ret);
            ChunkTask *done = (ChunkTask *)ret;

            /* Build result JSON — 2× MAX_MSG_SIZE to avoid truncation warning */
            static char result_json[MAX_MSG_SIZE * 2];
            build_result_json(result_json, sizeof(result_json),
                              done->chunk_id,
                              done->result,
                              done->word_count,
                              slave_id,
                              done->thread_id_str);

            /* Send back to master */
            if (send_msg(sockfd, result_json) < 0) {
                fprintf(stderr, "[SLAVE] Failed to send result for chunk_id=%d\n",
                        done->chunk_id);
            } else {
                printf("[SLAVE] Sent result for chunk_id=%d (words=%d, thread=%s)\n",
                       done->chunk_id, done->word_count, done->thread_id_str);
                fflush(stdout);
            }
            free(done);
        }
        active = 0;  /* reset after collecting all */
    }

    close(sockfd);

    /* Cleanup libcurl globally */
    curl_global_cleanup();

    printf("[SLAVE] Shutdown complete.\n");
    return 0;
}
