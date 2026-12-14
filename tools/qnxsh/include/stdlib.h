#ifndef QNXSH_STDLIB_H
#define QNXSH_STDLIB_H
#include <_qnx.h>
void *malloc(size_t);
void free(void *);
void exit(int) __attribute__((noreturn));
int atexit(void (*)(void));
#endif
