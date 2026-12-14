#ifndef QNXSH_STRING_H
#define QNXSH_STRING_H
#include <_qnx.h>
int memcmp(const void *, const void *, size_t);
void *memcpy(void *, const void *, size_t);
void *memset(void *, int, size_t);
int strcmp(const char *, const char *);
size_t strlen(const char *);
void *memmove(void *, const void *, size_t);
char *strstr(const char *, const char *);
char *strchr(const char *, int);
int strncmp(const char *, const char *, size_t);
char *strerror(int);
#endif
