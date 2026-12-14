#ifndef QNXSH_PTHREAD_H
#define QNXSH_PTHREAD_H
#include <_qnx.h>
#include <time.h>
/* QNX sync objects are 8 bytes {count, owner}; initializers checked against the .data of
   upstream cicaalive: mutex {0x80000000, 0xffffffff}, cond {0xfffffffb, 0xffffffff} */
typedef int pthread_t;
typedef struct { int __count; unsigned __owner; } pthread_mutex_t;
typedef struct { int __count; unsigned __owner; } pthread_cond_t;
#define PTHREAD_MUTEX_INITIALIZER { (int)0x80000000, 0xffffffffu }
#define PTHREAD_COND_INITIALIZER  { (int)0xfffffffb, 0xffffffffu }
typedef struct __qnxsh_pthread_attr pthread_attr_t;   /* opaque: only NULL is passed */
int pthread_create(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
int pthread_join(pthread_t, void **);
int pthread_mutex_lock(pthread_mutex_t *);
int pthread_mutex_unlock(pthread_mutex_t *);
int pthread_cond_wait(pthread_cond_t *, pthread_mutex_t *);
int pthread_cond_timedwait(pthread_cond_t *, pthread_mutex_t *, const struct timespec *);
int pthread_cond_broadcast(pthread_cond_t *);
int pthread_cond_signal(pthread_cond_t *);
int sched_yield(void);
#endif
