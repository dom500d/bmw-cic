#ifndef QNXSH_ERRNO_H
#define QNXSH_ERRNO_H
extern int *__get_errno_ptr(void);   /* checked: upstream binaries import it */
#define errno (*__get_errno_ptr())
#define EOK 0
#define EINTR 4
#define EXDEV 18
#endif
