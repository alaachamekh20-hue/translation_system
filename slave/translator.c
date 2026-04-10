/*
 * slave/translator.c
 * Distributed Book Translation System — Real API Integration
 *
 * Uses libcurl to perform Neural Machine Translation via an external API.
 * This ensures high-quality results while keeping the C workers parallel.
 */

#include "translator.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <ctype.h>
#include <curl/curl.h>

/* ── Configuration ─────────────────────────────────────────────────────── */

/* 
 * Target Translation API (LibreTranslate example). 
 * In a production system, this could be a local instance or a cloud API.
 */
#define API_URL "http://127.0.0.1:5002/translate"

/* ── helpers ────────────────────────────────────────────────────────────── */

/** Struct to capture curl response. */
struct MemoryStruct {
    char *memory;
    size_t size;
};

/** libcurl callback to write response to memory. */
static size_t WriteMemoryCallback(void *contents, size_t size, size_t nmemb, void *userp) {
    size_t realsize = size * nmemb;
    struct MemoryStruct *mem = (struct MemoryStruct *)userp;

    char *ptr = realloc(mem->memory, mem->size + realsize + 1);
    if (!ptr) {
        printf("[ERROR] not enough memory (realloc returned NULL)\n");
        return 0;
    }

    mem->memory = ptr;
    memcpy(&(mem->memory[mem->size]), contents, realsize);
    mem->size += realsize;
    mem->memory[mem->size] = 0;

    return realsize;
}

/** 
 * Simple JSON extractor for "translatedText".
 * Since we want to avoid heavy dependencies like cJSON for a C project,
 * we use a robust string search for this specific API.
 */
static void extract_translated_text(const char *json, char *dst, size_t max_len) {
    const char *key = "\"translatedText\"";
    const char *p = strstr(json, key);
    if (!p) {
        strncpy(dst, "[ERROR: Key not found]", max_len);
        return;
    }
    p += strlen(key);
    
    /* Find colon */
    p = strchr(p, ':');
    if (!p) {
        strncpy(dst, "[ERROR: Colon not found]", max_len);
        return;
    }
    p++;
    
    /* Skip whitespace */
    while (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') p++;
    
    /* Find opening quote */
    if (*p != '"') {
        strncpy(dst, "[ERROR: Quote not found]", max_len);
        return;
    }
    p++;
    
    const char *start = p;
    const char *end = strstr(start, "\"");
    if (!end) {
        strncpy(dst, "[ERROR: Unterminated string]", max_len);
        return;
    }

    size_t len = (size_t)(end - start);
    if (len >= max_len) len = max_len - 1;

    memcpy(dst, start, len);
    dst[len] = '\0';
}

/** Count words in a string. */
static int count_words(const char *s) {
    int count = 0, in_word = 0;
    while (*s) {
        if (isspace((unsigned char)*s)) {
            in_word = 0;
        } else if (!in_word) {
            in_word = 1;
            count++;
        }
        s++;
    }
    return count;
}

/* ── pthread entry point ─────────────────────────────────────────────────── */

void *translate_thread(void *arg) {
    ChunkTask *task = (ChunkTask *)arg;
    CURL *curl_handle;
    CURLcode res;

    struct MemoryStruct chunk;
    chunk.memory = malloc(1);  /* will be grown by realloc */
    chunk.size = 0;

    /* Record thread ID for logging */
    pthread_t tid = pthread_self();
    snprintf(task->thread_id_str, sizeof(task->thread_id_str), "%lu", (unsigned long)tid);

    fprintf(stdout, "[Thread %s] CALLING API for chunk_id=%d\n", task->thread_id_str, task->chunk_id);
    fflush(stdout);

    curl_handle = curl_easy_init();
    if (curl_handle) {
        /* Construct the POST data */
        /* Note: In a real system, we'd URL-encode the text. 
           For this project, we'll keep it simple or use curl_easy_escape. */
        char *encoded_text = curl_easy_escape(curl_handle, task->text, (int)strlen(task->text));
        char post_data[MAX_CHUNK_SIZE + 512];
        snprintf(post_data, sizeof(post_data), "q=%s&source=fr&target=en&format=text", encoded_text);
        curl_free(encoded_text);

        curl_easy_setopt(curl_handle, CURLOPT_URL, API_URL);
        curl_easy_setopt(curl_handle, CURLOPT_POSTFIELDS, post_data);
        curl_easy_setopt(curl_handle, CURLOPT_WRITEFUNCTION, WriteMemoryCallback);
        curl_easy_setopt(curl_handle, CURLOPT_WRITEDATA, (void *)&chunk);
        
        /* Set a timeout to avoid hanging threads */
        curl_easy_setopt(curl_handle, CURLOPT_TIMEOUT, 10L);

        /* Perform the request */
        res = curl_easy_perform(curl_handle);

        if (res != CURLE_OK) {
            fprintf(stderr, "[Thread %s] curl_easy_perform() failed: %s\n",
                    task->thread_id_str, curl_easy_strerror(res));
            snprintf(task->result, MAX_CHUNK_SIZE, "[ERROR: API Connection Failed]");
        } else {
            /* Success! Extract the result from JSON */
            extract_translated_text(chunk.memory, task->result, MAX_CHUNK_SIZE);
        }

        curl_easy_cleanup(curl_handle);
    } else {
        snprintf(task->result, MAX_CHUNK_SIZE, "[ERROR: Could not init CURL]");
    }

    /* Count translated words */
    task->word_count = count_words(task->result);

    if (chunk.memory) free(chunk.memory);

    fprintf(stdout, "[Thread %s] DONE chunk_id=%d\n", task->thread_id_str, task->chunk_id);
    fflush(stdout);

    return arg;
}
