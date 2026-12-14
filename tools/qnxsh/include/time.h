#ifndef QNXSH_TIME_H
#define QNXSH_TIME_H
#include <_qnx.h>
typedef long time_t;
typedef int clockid_t;
struct timespec { time_t tv_sec; long tv_nsec; };
/* checked: upstream cicaalive clock_gettime(0, ..) for CLOCK_REALTIME, (2, ..) for CLOCK_MONOTONIC */
#define CLOCK_REALTIME  0
#define CLOCK_MONOTONIC 2
int clock_gettime(clockid_t, struct timespec *);
time_t time(time_t *);
int nanosleep(const struct timespec *, struct timespec *);
#endif
