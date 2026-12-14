#ifndef QNXSH_SYS_MMAN_H
#define QNXSH_SYS_MMAN_H
#include <_qnx.h>
/* checked: upstream cicaalive mmap(0, len, 0x300, 1, fd, 0) = PROT_READ|PROT_WRITE, MAP_SHARED
   (QNX's PROT_* values are not Linux's); shm_open(name, 0x102 = O_RDWR|O_CREAT, 0666) */
#define PROT_NONE  0
#define PROT_READ  0x100
#define PROT_WRITE 0x200
#define PROT_EXEC  0x400
#define MAP_SHARED  1
#define MAP_PRIVATE 2
#define MAP_FAILED ((void *)-1)
void *mmap(void *, size_t, int, int, int, off_t);
int munmap(void *, size_t);
int shm_open(const char *, int, ...);
int shm_unlink(const char *);
#endif
