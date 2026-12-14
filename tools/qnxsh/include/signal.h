#ifndef QNXSH_SIGNAL_H
#define QNXSH_SIGNAL_H
#include <_qnx.h>
/* checked: upstream cicaalive signal(13, 1) = signal(SIGPIPE, SIG_IGN); sigaction(11)/(10) for
   SIGSEGV/SIGBUS; memset(&sa, 0, 16); handler at offset 0, sa_flags = 2 (SA_SIGINFO) at 4;
   the fault handler reads si_addr at offset 20 of siginfo_t */
#define SIGILL  4
#define SIGFPE  8
#define SIGBUS  10
#define SIGSEGV 11
#define SIGPIPE 13
#define SA_SIGINFO 2
typedef void (*__sighandler_t)(int);
#define SIG_DFL ((__sighandler_t)0)
#define SIG_IGN ((__sighandler_t)1)
#define SIG_ERR ((__sighandler_t)-1)
typedef struct { long __bits[2]; } sigset_t;
typedef struct {
    int si_signo, si_code, si_errno;
    int __pad[2];
    void *si_addr;                   /* offset 20 */
    int __rest[2];
} siginfo_t;
struct sigaction {
    union { void (*sa_handler)(int); void (*sa_sigaction)(int, siginfo_t *, void *); } __u;
    int sa_flags;                    /* offset 4 */
    sigset_t sa_mask;                /* offset 8, total 16 */
};
#define sa_handler __u.sa_handler
#define sa_sigaction __u.sa_sigaction
__sighandler_t signal(int, __sighandler_t);
int sigaction(int, const struct sigaction *, struct sigaction *);
typedef char __qnxsh_check_sigaction[(sizeof(struct sigaction) == 16) ? 1 : -1];
#endif
