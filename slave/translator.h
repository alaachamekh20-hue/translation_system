/*
 * slave/translator.h
 * Defines the ChunkTask struct and the pthread entry point for translation.
 */
#ifndef TRANSLATOR_H
#define TRANSLATOR_H

#define MAX_CHUNK_SIZE (512 * 1024)   /* 512 KB per chunk */

/**
 * ChunkTask — passed to each pthread as its argument.
 * The thread fills in `result` and `word_count` before returning.
 */
typedef struct {
    int   chunk_id;
    char  text[MAX_CHUNK_SIZE];
    char  result[MAX_CHUNK_SIZE];
    int   word_count;
    char  thread_id_str[64];        /* printed pthread ID */
} ChunkTask;

/**
 * translate_thread — pthread entry point.
 * arg must be a pointer to a heap-allocated ChunkTask.
 * The thread fills result[] and word_count, then returns arg.
 */
void *translate_thread(void *arg);

#endif /* TRANSLATOR_H */
