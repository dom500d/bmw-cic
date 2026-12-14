#ifndef QNXSH_STDLIB_H
#define QNXSH_STDLIB_H
#include <_qnx.h>
void *malloc(size_t);
void free(void *);
void exit(int) __attribute__((noreturn));
int atexit(void (*)(void));
void *calloc(size_t, size_t);
void *realloc(void *, size_t);
int rand(void);
int atoi(const char *);
long strtol(const char *, char **, int);
unsigned long strtoul(const char *, char **, int);
#endif
