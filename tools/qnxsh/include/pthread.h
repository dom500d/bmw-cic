#ifndef QNXSH_PTHREAD_H
#define QNXSH_PTHREAD_H
#include <_qnx.h>
#include <time.h>
#include <sched.h>
/* QNX sync objects are 8 bytes {count, owner}; initializers checked against the .data of
   upstream cicaalive: mutex {0x80000000, 0xffffffff}, cond {0xfffffffb, 0xffffffff} */
typedef int pthread_t;
typedef struct { int __count; unsigned __owner; } pthread_mutex_t;
typedef struct { int __count; unsigned __owner; } pthread_cond_t;
#define PTHREAD_MUTEX_INITIALIZER { (int)0x80000000, 0xffffffffu }
#define PTHREAD_COND_INITIALIZER  { (int)0xfffffffb, 0xffffffffu }
/* checked: upstream libcicaa.so cicaa_start (0x3ee6c) has an 80-byte frame holding only
   `pthread_attr_t a` at sp+0 and `pthread_t t` at sp+76, so QNX's pthread_attr_t is at most
   76 bytes (exactly 76 unless GCC 3.3 left a gap). It is only passed by pointer to libc,
   so 76 opaque bytes is always enough. pthread_attr_setdetachstate(&a, 1): DETACHED = 1;
   pthread_attr_setstacksize(&a, 0x80000). */
typedef struct { int __qnxsh_opaque[19]; } pthread_attr_t;
#define PTHREAD_CREATE_DETACHED 1
int pthread_attr_init(pthread_attr_t *);
int pthread_attr_setdetachstate(pthread_attr_t *, int);
int pthread_attr_setstacksize(pthread_attr_t *, size_t);
int pthread_detach(pthread_t);
int pthread_create(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
int pthread_join(pthread_t, void **);
int pthread_mutex_lock(pthread_mutex_t *);
int pthread_mutex_unlock(pthread_mutex_t *);
int pthread_cond_wait(pthread_cond_t *, pthread_mutex_t *);
int pthread_cond_timedwait(pthread_cond_t *, pthread_mutex_t *, const struct timespec *);
int pthread_cond_broadcast(pthread_cond_t *);
int pthread_cond_signal(pthread_cond_t *);
#endif
