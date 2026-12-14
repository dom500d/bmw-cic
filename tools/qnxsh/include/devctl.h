#ifndef QNXSH_DEVCTL_H
#define QNXSH_DEVCTL_H
#include <_qnx.h>
int devctl(int fd, int dcmd, void *data, size_t nbytes, int *info);
#endif
