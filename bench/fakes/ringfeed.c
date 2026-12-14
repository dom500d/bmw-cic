/* Producer: libcicaa's own aa_video.c + aa_video_native.c (car code path, not HOST_TEST) feed the
   /cicaa_live ring from an Annex-B clip at 30 fps, looping. Usage: ringfeed clip.h264 seconds */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <unistd.h>
#include "aa_video.h"
static void lg(const char *f, ...) { va_list a; va_start(a, f); fprintf(stderr, "[FEED] "); vfprintf(stderr, f, a); fputc('\n', stderr); va_end(a); }
static size_t sc(const unsigned char *b, size_t n, size_t i) { for (; i + 3 < n; i++) if (!b[i] && !b[i+1] && !b[i+2] && b[i+3] == 1) return i; return n; }
int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "rb"); unsigned char *v; long n; int secs = atoi(argv[2]), pushed = 0, rej = 0; unsigned long long ts = 0;
    fseek(f, 0, SEEK_END); n = ftell(f); fseek(f, 0, SEEK_SET); v = malloc(n); fread(v, 1, n, f); fclose(f);
    if (av_open(lg, 800, 480)) { lg("av_open failed"); return 1; }
    for (int frame = 0; frame < secs * 30;) {
        size_t pos = sc(v, n, 0), start = pos;
        while (pos < (size_t)n && frame < secs * 30) {
            size_t nx = sc(v, n, pos + 4); int t = v[pos + 4] & 31;
            if (t == 1 || t == 5) { static unsigned char m[1 << 18]; size_t len = nx - start;
                for (int i = 0; i < 8; i++) m[i] = (unsigned char)(ts >> (56 - 8 * i));
                memcpy(m + 8, v + start, len);
                if (av_push(0, m, 8 + len)) rej++; else pushed++;
                if (av_native_want_idr()) lg("reader asked for IDR (would toggle focus on the phone)");
                ts += 33333; frame++; start = nx; usleep(33333); }
            pos = nx;
        }
    }
    lg("pushed=%d rejected=%d", pushed, rej);
    av_close();
    return 0;
}
