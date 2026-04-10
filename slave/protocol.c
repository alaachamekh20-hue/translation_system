/*
 * slave/protocol.c
 * Implementation of length-prefixed JSON framing over TCP sockets.
 * Must match shared/protocol.py exactly (big-endian 4-byte length header).
 */

#include "protocol.h"
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <arpa/inet.h>   /* htonl, ntohl */
#include <unistd.h>
#include <errno.h>

/* ── helpers ────────────────────────────────────────────────────────────── */

/** Send exactly `n` bytes from buf. Returns 0 on success, -1 on error. */
static int send_all(int fd, const char *buf, size_t n) {
    size_t sent = 0;
    while (sent < n) {
        ssize_t r = write(fd, buf + sent, n - sent);
        if (r <= 0) {
            perror("send_all: write");
            return -1;
        }
        sent += (size_t)r;
    }
    return 0;
}

/** Read exactly `n` bytes into buf. Returns 0 on success, -1 on error/EOF. */
static int recv_all(int fd, char *buf, size_t n) {
    size_t got = 0;
    while (got < n) {
        ssize_t r = read(fd, buf + got, n - got);
        if (r <= 0) {
            if (r == 0) fprintf(stderr, "recv_all: connection closed by peer\n");
            else        perror("recv_all: read");
            return -1;
        }
        got += (size_t)r;
    }
    return 0;
}

/* ── public API ─────────────────────────────────────────────────────────── */

int send_msg(int sockfd, const char *json) {
    size_t payload_len = strlen(json);
    if (payload_len > MAX_MSG_SIZE) {
        fprintf(stderr, "send_msg: payload too large (%zu bytes)\n", payload_len);
        return -1;
    }

    /* 4-byte big-endian length header */
    uint32_t net_len = htonl((uint32_t)payload_len);

    if (send_all(sockfd, (const char *)&net_len, 4) < 0) return -1;
    if (send_all(sockfd, json, payload_len) < 0)         return -1;
    return 0;
}

int recv_msg(int sockfd, char *buf, size_t max_len) {
    /* Read 4-byte header */
    uint32_t net_len = 0;
    if (recv_all(sockfd, (char *)&net_len, 4) < 0) return -1;

    uint32_t msg_len = ntohl(net_len);
    if (msg_len == 0 || msg_len > MAX_MSG_SIZE || msg_len >= (uint32_t)max_len) {
        fprintf(stderr, "recv_msg: invalid message length %u\n", msg_len);
        return -1;
    }

    /* Read payload */
    if (recv_all(sockfd, buf, msg_len) < 0) return -1;

    buf[msg_len] = '\0';   /* null-terminate */
    return (int)msg_len;
}
