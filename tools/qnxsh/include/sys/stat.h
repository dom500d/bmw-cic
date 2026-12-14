#ifndef QNXSH_SYS_STAT_H
#define QNXSH_SYS_STAT_H
#include <_qnx.h>
/* struct stat is not declared on purpose: its QNX layout has not been verified. */
int mkdir(const char *, mode_t);
#endif
