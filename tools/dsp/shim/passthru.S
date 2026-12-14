/* Pass-through shim for the DSP codec layer (CAL_Dec_C64x).
 *
 * BMW's video-decoder driver reaches the codec layer only through a 13-word function
 * table (TI xDAIS IALG + XDM-style process/control; see
 * reports/DSP decoder swap feasibility.md). build_shim.py points 12 of those words at
 * the wrappers below. Every wrapper forwards to the original function unchanged.
 *   - every slot counts its calls;
 *   - process (slot 9) is also timed with the firmware's CLK_gethtime. The driver calls
 *     it with input (decode an access unit, vddAssembleDecodeUnit) and with inBufs = NULL
 *     (fetch a picture, vddGetPicture); the two kinds are counted separately. Every
 *     256 calls of a kind it logs "AAPSHIM dec|get ..." through the firmware's own log
 *     function, so the line lands in cicaalive.log. sum/max are in 62.5 MHz timer ticks
 *     (16 ns); t is the clock at that moment, so between two lines of a kind
 *     sum / (t2 - t1) is that kind's share of DSP time. The driver calls process once
 *     per NAL unit (decode) and fetches after each (reports/DSP codec interface map.md).
 *
 * Values from build_shim.py (--defsym), found in the image it patches:
 *   ORIG1..ORIG12  original table entries (slot 0 is implementationId, not a function)
 *   HTIME          CLK_gethtime: returns the time in timer ticks in A4
 *   LOGF           log(level, fmt, ...): level in A4; fmt and the values on the stack
 *                  from SP+4, as the firmware's own call sites do
 *   LOGLVL         level of our log line
 *
 * Registers: the C6000 ABI passes arguments in A4 B4 A6 B6 A8 B8 A10 B10 A12 B12 and
 * returns in A4; B3 is the return address, B15 the stack pointer (points at the first
 * free word). Before the original call we only touch A5, A7 and B5, which are neither
 * arguments nor callee-saved. Delay slots: loads 4, branches 5, written out as NOPs.
 */
        .text
        .global w_proc

/* ---- forwarding wrappers: count the call, then jump to the original. B3 untouched,
 * so the original returns straight to our caller. */
        .macro  PASS idx, orig
        .global pass_\idx
pass_\idx:
        mvkl    .s1     counts + 4 * \idx, a5
        mvkh    .s1     counts + 4 * \idx, a5
        ldw     .d1t1   *a5, a7
        mvkl    .s2     \orig, b5
        mvkh    .s2     \orig, b5
        nop     2                       ; ldw result ready after 4 slots
        add     .l1     1, a7, a7
        b       .s2     b5
        stw     .d1t1   a7, *a5
        nop     4                       ; 5 branch delay slots
        .endm

        PASS    1, ORIG1
        PASS    2, ORIG2
        PASS    3, ORIG3
        PASS    4, ORIG4
        PASS    5, ORIG5
        PASS    6, ORIG6
        PASS    7, ORIG7
        PASS    8, ORIG8
        PASS    10, ORIG10
        PASS    11, ORIG11
        PASS    12, ORIG12

/* ---- process (slot 9): time the original call.
 * Frame of 48 bytes: SP+4..SP+20 the 5 arguments, SP+24 t0, SP+28 result,
 * SP+48 (the caller's SP) our B3. The log call reuses SP+4..SP+16 for its stack args. */
w_proc:
        stw     .d2t2   b3, *b15--[12]
        stw     .d2t1   a4, *+b15[1]
        stw     .d2t2   b4, *+b15[2]
        stw     .d2t1   a6, *+b15[3]
        stw     .d2t2   b6, *+b15[4]
        stw     .d2t1   a8, *+b15[5]
        mvkl    .s2     HTIME, b5
        mvkh    .s2     HTIME, b5
        b       .s2     b5
        addkpc  .s2     p_t0, b3, 4
p_t0:   stw     .d2t1   a4, *+b15[6]    ; t0
        ldw     .d2t1   *+b15[1], a4
        ldw     .d2t2   *+b15[2], b4
        ldw     .d2t1   *+b15[3], a6
        ldw     .d2t2   *+b15[4], b6
        ldw     .d2t1   *+b15[5], a8
        mvkl    .s2     ORIG9, b5
        mvkh    .s2     ORIG9, b5
        b       .s2     b5              ; loads land before the target's first packet
        addkpc  .s2     p_ret, b3, 4
p_ret:  stw     .d2t1   a4, *+b15[7]    ; the original's result
        mvkl    .s2     HTIME, b5
        mvkh    .s2     HTIME, b5
        b       .s2     b5
        addkpc  .s2     p_t1, b3, 4
p_t1:   ldw     .d2t2   *+b15[6], b6    ; t0 (A4 = t1)
        ldw     .d2t2   *+b15[2], b0    ; inBufs: NULL = fetch a picture
        mvkl    .s1     stats_get, a5
        mvkh    .s1     stats_get, a5
        mvkl    .s2     fmt_get, b4
        mvkh    .s2     fmt_get, b4
        nop     1                       ; B0 ready 4 slots after its load
  [b0]  mvkl    .s1     stats_dec, a5
  [b0]  mvkh    .s1     stats_dec, a5
  [b0]  mvkl    .s2     fmt_dec, b4
  [b0]  mvkh    .s2     fmt_dec, b4
        ldw     .d1t1   *+a5[0], a6     ; n
        ldw     .d1t1   *+a5[1], a7     ; sum
        ldw     .d1t1   *+a5[2], a8     ; max
        nop     4
        mv      .l1     a4, a9          ; keep t1: logged, gives the decoder's share of time
        sub     .l1x    a4, b6, a4      ; ticks for this call (unsigned wrap is fine)
        add     .l1     1, a6, a6
        add     .l1     a4, a7, a7
        cmpgtu  .l1     a4, a8, a1
  [a1]  mv      .l1     a4, a8
        stw     .d1t1   a6, *+a5[0]
        stw     .d1t1   a7, *+a5[1]
        stw     .d1t1   a8, *+a5[2]
        extu    .s1     a6, 24, 24, a2  ; n % 256
  [a2]  b       .s1     p_done
        nop     5
        /* every 256th call of this kind: log(LOGLVL, fmt, n, sum, max, t), restart window */
        stw     .d2t2   b4, *+b15[1]
        stw     .d2t1   a6, *+b15[2]
        stw     .d2t1   a7, *+b15[3]
        stw     .d2t1   a8, *+b15[4]
        stw     .d2t1   a9, *+b15[5]
        zero    .l2     b4
        stw     .d1t2   b4, *+a5[1]
        stw     .d1t2   b4, *+a5[2]
        mvk     .s1     LOGLVL, a4
        mvkl    .s2     LOGF, b5
        mvkh    .s2     LOGF, b5
        b       .s2     b5
        addkpc  .s2     p_done, b3, 4
p_done: ldw     .d2t1   *+b15[7], a4    ; result
        ldw     .d2t2   *++b15[12], b3  ; pop the frame, restore B3
        nop     4
        b       .s2     b3
        nop     5

/* ---- data (this section is loaded into RAM, so it is writable) */
        .align  3
        .global stats_dec
stats_dec:
        .word   0, 0, 0                 ; process with input: calls, ticks in window, max
        .global stats_get
stats_get:
        .word   0, 0, 0                 ; process with inBufs = NULL: the same
        .global counts
counts: .space  4 * 13                  ; calls per table slot (slot 9 counted in stats)
fmt_dec: .asciz "AAPSHIM dec n=%d sum=%d max=%d t=%u (62.5 MHz ticks)"
fmt_get: .asciz "AAPSHIM get n=%d sum=%d max=%d t=%u (62.5 MHz ticks)"
        .align  3
        .global shim_end
shim_end:
