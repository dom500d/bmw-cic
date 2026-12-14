#ifndef QNXSH_ASSERT_H
#define QNXSH_ASSERT_H
/* Deliberately empty. mbed TLS includes <assert.h> only for C11 static_assert (absent in
   C99, so it uses its own fallback) and calls no assert(). Upstream libcicaa.so imports no
   assert function either. QNX's assert() failure routine is not declared here: code that
   calls assert() fails to build instead of linking against a guessed name. */
#endif
