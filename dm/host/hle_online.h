// The upstream's in-host online services (an own server for a game's service names) are not part of this app: every hook of hle_net.c and hle_offline.c keeps its offline answer.
// These stand-ins let the socket hooks stay word for word the upstream's (Banana Native f3149731), so a later port of them applies.
#pragma once
#include <stddef.h>
#include <stdint.h>
static inline int dm_onl_on(void) { return 0; }
static inline int dm_onl_fd(int fd) { (void)fd; return 0; }
static inline int dm_onl_socket(int family, int type, int proto) { (void)family; (void)type; (void)proto; return -1; }
static inline int dm_onl_connect(int fd, const void *addr, unsigned len) { (void)fd; (void)addr; (void)len; return -1; }
static inline long dm_onl_send(int fd, const void *buf, unsigned long n, int flags) { (void)fd; (void)buf; (void)n; (void)flags; return -1; }
static inline long dm_onl_recv(int fd, void *buf, unsigned long n, int flags) { (void)fd; (void)buf; (void)n; (void)flags; return -1; }
static inline long dm_onl_sendmsg(int fd, const void *msg, int flags) { (void)fd; (void)msg; (void)flags; return -1; }
static inline long dm_onl_recvmsg(int fd, void *msg, int flags) { (void)fd; (void)msg; (void)flags; return -1; }
static inline int dm_onl_close(int fd) { (void)fd; return -1; }
static inline int dm_onl_shutdown(int fd, int how) { (void)fd; (void)how; return -1; }
static inline int dm_onl_fcntl(int fd, int cmd, long arg) { (void)fd; (void)cmd; (void)arg; return -1; }
static inline int dm_onl_plain(int fd, const char *host) { (void)fd; (void)host; return -1; }
static inline int dm_onl_setsockopt(int fd, int level, int opt, const void *value, unsigned len) { (void)fd; (void)level; (void)opt; (void)value; (void)len; return -1; }
static inline int dm_onl_getsockopt(int fd, int level, int opt, void *value, unsigned *len) { (void)fd; (void)level; (void)opt; (void)value; (void)len; return -1; }
static inline int dm_onl_name(int fd, int peer, void *addr, unsigned *len) { (void)fd; (void)peer; (void)addr; (void)len; return -1; }
static inline int dm_onl_revents(int fd, int events) { (void)fd; (void)events; return 0; }
static inline int dm_onl_getaddrinfo(const char *host, const char *service, void **res) { (void)host; (void)service; (void)res; return -1; }
static inline int dm_onl_freeaddrinfo(void *ai) { (void)ai; return 0; }
static inline const uint8_t *dm_onl_ca(size_t *len) { (void)len; return NULL; }
