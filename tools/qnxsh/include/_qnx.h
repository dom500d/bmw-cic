/* Minimal QNX 6.3 (SH4, libc.so.2) declarations for building this project with GNU
 * tools instead of QNX Momentics. Only what the project's sources use is declared.
 * Values come from QNX's documented API and were checked against upstream binaries
 * built with QNX's own headers (see tools/qnxsh/README.md). */
#ifndef QNXSH__QNX_H
#define QNXSH__QNX_H
typedef unsigned int size_t;
typedef int ssize_t;
typedef long off_t;          /* 32-bit on QNX 6.3 without _FILE_OFFSET_BITS=64 */
typedef int pid_t;
typedef unsigned int mode_t;
#ifndef NULL
#define NULL ((void *)0)
#endif
#endif
