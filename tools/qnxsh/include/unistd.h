#ifndef QNXSH_UNISTD_H
#define QNXSH_UNISTD_H
#include <_qnx.h>
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
ssize_t read(int, void *, size_t);
ssize_t write(int, const void *, size_t);
off_t lseek(int, off_t, int);
int close(int);
int unlink(const char *);
int readlink(const char *, char *, size_t);
unsigned int sleep(unsigned int);
void sync(void);
int fsync(int);
#endif
