#ifndef QNXSH_STDIO_H
#define QNXSH_STDIO_H
#include <_qnx.h>
#include <stdarg.h>
typedef struct _Filet FILE;          /* opaque; libc.so.2 exports _Stdout (80 bytes) */
extern FILE _Stdout, _Stderr;
#define stdout (&_Stdout)
#define stderr (&_Stderr)
#define _IOFBF 0
#define _IOLBF 1
#define _IONBF 2                     /* checked: upstream dspload setvbuf(stdout, 0, 2, 0) */
#define EOF (-1)
int printf(const char *, ...);
int fprintf(FILE *, const char *, ...);
int vfprintf(FILE *, const char *, va_list);
int puts(const char *);
int setvbuf(FILE *, char *, int, size_t);
int fflush(FILE *);
FILE *fopen(const char *, const char *);
int fclose(FILE *);
int fscanf(FILE *, const char *, ...);
int sscanf(const char *, const char *, ...);
int snprintf(char *, size_t, const char *, ...);
int sprintf(char *, const char *, ...);
int vsnprintf(char *, size_t, const char *, va_list);
int fputc(int, FILE *);
int putchar(int);
int fileno(FILE *);
#endif
