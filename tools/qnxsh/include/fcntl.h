#ifndef QNXSH_FCNTL_H
#define QNXSH_FCNTL_H
#include <_qnx.h>
/* checked: upstream dspload open(out, 0x301 = O_WRONLY|O_CREAT|O_TRUNC, 0644), open(dev, 2 = O_RDWR) */
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR   2
/* checked: upstream libcicaa.so open(log, 0x109 = O_WRONLY|O_CREAT|O_APPEND, 0644) */
#define O_APPEND 0x8
#define O_CREAT  0x100
#define O_TRUNC  0x200
int open(const char *, int, ...);
#endif
