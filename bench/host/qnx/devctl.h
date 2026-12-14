#include <errno.h>
#define EOK 0
int devctl(int fd, int dcmd, void *data, unsigned n, int *info);
