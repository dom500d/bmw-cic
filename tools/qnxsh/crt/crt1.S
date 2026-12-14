/* Program start-up for QNX 6.3 SH4 executables built with GNU tools (our own code).
 * Same sequence as QNX's crt1, as seen in upstream binaries:
 *   loader enters with: r0 = exit function, @r15 = argc, argv[], 0, envp[], 0, auxv[]
 *   __set_fpscr(0xc0000)                       FPU mode SH4 GCC code expects
 *   _init_libc(argc, argv, envp, auxv, exitf)  exitf as the 5th argument (stack)
 *   exit(main(argc, argv, envp))
 * Not done (no C++ here): .init/.fini and constructors. */
        .text
        .global _start
        .type   _start, @function
        .align  2
_start:
        mov.l   .Lset_fpscr, r1
        mov.l   .Lfpscr, r4
        jsr     @r1
        mov.l   r0, @-r15           ! delay slot: exitf -> 5th argument of _init_libc
        mov     r15, r5
        mov.l   @(4,r15), r4        ! argc
        add     #8, r5              ! argv
        mov     r4, r1
        shll2   r1
        mov     r4, r10             ! keep argc, argv, envp in callee-saved registers
        mov     r5, r11
        mov     #4, r6
        add     r1, r6
        add     r5, r6              ! envp = argv + 4*argc + 4
        mov     r6, r7
1:      mov.l   @r7, r1             ! skip envp to its NULL
        tst     r1, r1
        bf.s    1b
        add     #4, r7              ! auxv = after the NULL
        mov.l   .Linit_libc, r0
        jsr     @r0
        mov     r6, r12             ! delay slot
        mov.l   .Lmain, r1
        mov     r10, r4
        mov     r11, r5
        jsr     @r1
        mov     r12, r6             ! delay slot
        mov.l   .Lexit, r1
        jmp     @r1
        mov     r0, r4              ! delay slot: exit(main(...))
        .align  2
.Lset_fpscr:  .long   __set_fpscr
.Lfpscr:      .long   0xc0000
.Linit_libc:  .long   _init_libc
.Lmain:       .long   main
.Lexit:       .long   exit
        .size   _start, . - _start
