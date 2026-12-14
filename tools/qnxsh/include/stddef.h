#ifndef QNXSH_STDDEF_H
#define QNXSH_STDDEF_H
#include <_qnx.h>
#define offsetof(t, m) __builtin_offsetof(t, m)
#endif
