#ifndef QNXSH_SYS_NEUTRINO_H
#define QNXSH_SYS_NEUTRINO_H
/* Only ClockCycles(), as cic_entropy.h uses it.
   checked: upstream libcicaa.so imports no ClockCycles; QNX's header inlines it on SH. In
   cic_jitter_entropy (0x3e5ec and 0x3e6d8) each call is two 32-bit loads, 0x7bff8014 minus
   0x7bff8018 (in that order), and the difference becomes the HIGH word of the 64-bit result
   (low word 0: the caller's 64-bit subtraction uses 0 for the low word of "now"). The same is
   done here, so the entropy code sees the same values as upstream. What the two words are
   (a counter page the kernel maps at that address) is not known; that user code can read them
   is shown by upstream running on the car. */
static __inline__ unsigned long long ClockCycles(void)
{
    unsigned __a = *(volatile unsigned *)0x7bff8014;
    unsigned __b = *(volatile unsigned *)0x7bff8018;
    return (unsigned long long)(__a - __b) << 32;
}
#endif
