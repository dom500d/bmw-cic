/* shm_open() replacement for host builds (see hostpaths.h): "/name" -> HOSTROOT/shmem/name. */
#include <fcntl.h>
#include <stdio.h>
#include <stdarg.h>

int host_shm_open(const char *name, int oflag, ...) {
    char p[512];
    int mode = 0666;
    if (oflag & O_CREAT) {
        va_list a;
        va_start(a, oflag);
        mode = va_arg(a, int);
        va_end(a);
    }
    snprintf(p, sizeof p, HOSTROOT "/shmem%s", name);
    return open(p, oflag, mode);
}
