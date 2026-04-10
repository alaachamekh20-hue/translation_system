/*
 * slave/protocol.h
 * Length-prefixed JSON framing — mirrors shared/protocol.py
 * Format: [4-byte big-endian length][JSON payload (UTF-8)]
 */
#ifndef PROTOCOL_H
#define PROTOCOL_H

#include <stddef.h>

#define MAX_MSG_SIZE (1024 * 1024)   /* 1 MB max message */

/**
 * send_msg — serialize and send a JSON string.
 * Returns 0 on success, -1 on error.
 */
int send_msg(int sockfd, const char *json);

/**
 * recv_msg — receive a full length-prefixed message.
 * Writes into `buf` (must be at least MAX_MSG_SIZE bytes).
 * Returns number of bytes read, or -1 on error / peer closed.
 */
int recv_msg(int sockfd, char *buf, size_t max_len);

#endif /* PROTOCOL_H */
