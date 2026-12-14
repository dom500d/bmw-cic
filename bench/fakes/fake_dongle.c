/* Host test for the CarPlay dongle backend (src/libcicaa/ccpa_core.c, CICAA_HOST_TEST):
 * ccpa_session() <-> an in-process fake Carlinkit CPC200-CCPA dongle over a socketpair.
 * Protocol as in ccpa_core.c / node-CarPlay (MIT): 16-byte header magic 0x55AA55AA | len |
 * type | ~type, little-endian, then the payload.
 *
 * The fake dongle checks the head unit's start sequence (screen_dpi, Open with the size
 * from ccpa.txt, box settings, Wi-Fi/mic/audio commands, delayed Wi-Fi connect), answers
 * like a real dongle (Open, software version, Plugged phoneType=3 = CarPlay), streams the
 * clip's access units as VideoData, sends audio, checks heartbeats and the key-frame
 * request, turns iDrive input into CarPlay commands, unplugs and re-plugs the phone, and
 * finally checks that Disconnect ends the session with DisconnectPhone.
 *
 * usage: fake_dongle clip.h264 [frames]   (writes consumer_out.h264; ccpa.txt and
 *        ccpa_usbaudio.on are read by the head unit from HOSTROOT/aap) */
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <poll.h>
#include <fcntl.h>
#include <time.h>
#include <pthread.h>
#include <sys/socket.h>
#include <sys/mman.h>
#include "aa_core.h"
#include "aa_video.h"
#include "aa_aring.h"
#include "aap_paths.h"
#include "ccpa_core.h"

int cicaa_input(int kind, int code, int value);
/* cicaa.c is in the host library and references the USB layer; the transport here is ours */
int aa_usb_open(aa_log_fn lg, aa_status_fn st, int w, aa_transport_t *t) { (void)lg; (void)st; (void)w; (void)t; return -1; }
int aa_usb_open2(aa_log_fn lg, aa_status_fn st, int w, int c, aa_transport_t *t) { (void)lg; (void)st; (void)w; (void)c; (void)t; return -1; }
void aa_usb_close(void) {}

static int g_fails;
#define CHECK(c, ...) do { if (c) { fprintf(stderr, "[DONGLE] ok    "); fprintf(stderr, __VA_ARGS__); fputc('\n', stderr); } \
                           else { fprintf(stderr, "[DONGLE] CHECK FAILED: "); fprintf(stderr, __VA_ARGS__); fputc('\n', stderr); g_fails++; } } while (0)

static void hu_log(const char *f, ...) { va_list a; va_start(a, f); fprintf(stderr, "[HU] "); vfprintf(stderr, f, a); fputc('\n', stderr); va_end(a); }
static char g_status[16][96]; static int g_nst; static pthread_mutex_t g_stmu = PTHREAD_MUTEX_INITIALIZER;
static void hu_st(const char *s)
{
    fprintf(stderr, "[HU STATUS] %s\n", s);
    pthread_mutex_lock(&g_stmu);
    if (g_nst < 16) { snprintf(g_status[g_nst], sizeof g_status[0], "%s", s); g_nst++; }
    pthread_mutex_unlock(&g_stmu);
}
static int status_count(const char *sub)
{
    int i, n = 0;
    pthread_mutex_lock(&g_stmu);
    for (i = 0; i < g_nst; i++) if (strstr(g_status[i], sub)) n++;
    pthread_mutex_unlock(&g_stmu);
    return n;
}

/* ---- HU transport: fd with poll timeout (like the USB bulk transport) ---- */
static int t_send(void *c, const unsigned char *b, int n) { int fd = *(int *)c, d = 0; while (d < n) { int w = (int)write(fd, b + d, n - d); if (w <= 0) return -1; d += w; } return n; }
static int t_recv(void *c, unsigned char *b, int n, int ms) {
    int fd = *(int *)c; struct pollfd p = {fd, POLLIN, 0};
    int r = poll(&p, 1, ms); if (r == 0) return 0; if (r < 0) return -1;
    r = (int)read(fd, b, n); return r > 0 ? r : -1;
}

/* ---- dongle side ---- */
enum { T_OPEN = 0x01, T_PLUGGED = 0x02, T_UNPLUGGED = 0x04, T_VIDEO = 0x06, T_AUDIO = 0x07,
       T_COMMAND = 0x08, T_DISCONNECT_PHONE = 0x0f, T_BOXSETTINGS = 0x19, T_SENDFILE = 0x99,
       T_HEARTBEAT = 0xaa, T_SWVERSION = 0xcc };
static int dfd;
static unsigned get32(const unsigned char *p) { return (unsigned)p[0] | (unsigned)p[1] << 8 | (unsigned)p[2] << 16 | (unsigned)p[3] << 24; }
static void put32(unsigned char *p, unsigned v) { p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8); p[2] = (unsigned char)(v >> 16); p[3] = (unsigned char)(v >> 24); }
static unsigned long long now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (unsigned long long)t.tv_sec * 1000 + (unsigned long long)t.tv_nsec / 1000000; }

static void dsend(unsigned type, const void *p, unsigned n)
{
    unsigned char h[16]; const unsigned char *b = p; unsigned d = 0;
    put32(h, 0x55AA55AAu); put32(h + 4, n); put32(h + 8, type); put32(h + 12, ~type);
    if (write(dfd, h, 16) != 16) { perror("dongle write"); exit(2); }
    while (d < n) { ssize_t w = write(dfd, b + d, n - d); if (w <= 0) { perror("dongle write"); exit(2); } d += (unsigned)w; }
}
static int rd_full(unsigned char *b, unsigned n, int ms)
{
    unsigned got = 0;
    while (got < n) {
        struct pollfd p = {dfd, POLLIN, 0};
        int r = poll(&p, 1, got ? 1000 : ms);
        if (r <= 0) return got ? -1 : 0;
        r = (int)read(dfd, b + got, n - got);
        if (r <= 0) return -1;
        got += (unsigned)r;
    }
    return 1;
}

/* everything the head unit sent, in order */
static struct { unsigned type, len, val; char name[48]; unsigned long long t; } g_rx[512];
static int g_nrx, g_bad_hdr;
static unsigned char g_pay[4096];
static unsigned g_open[3], g_dpi_file = 0; static char g_box[200];
static int drain(int ms)                      /* read messages for up to ms; returns count */
{
    unsigned long long end = now_ms() + (unsigned long long)ms; int n = 0;
    for (;;) {
        unsigned char h[16]; unsigned len, type; int left = (int)(end - now_ms()), r;
        if (left < 0) left = 0;
        r = rd_full(h, 16, left);
        if (r <= 0) { if (r < 0) { fprintf(stderr, "[DONGLE] HU closed the link\n"); } return n; }
        if (get32(h) != 0x55AA55AAu || get32(h + 12) != ~get32(h + 8)) { g_bad_hdr++; continue; }
        len = get32(h + 4); type = get32(h + 8);
        if (len > sizeof g_pay || (len && rd_full(g_pay, len, 1000) != 1)) { g_bad_hdr++; return n; }
        if (g_nrx < 512) {
            g_rx[g_nrx].type = type; g_rx[g_nrx].len = len; g_rx[g_nrx].t = now_ms();
            g_rx[g_nrx].val = len >= 4 ? get32(g_pay) : 0; g_rx[g_nrx].name[0] = 0;
            if (type == T_SENDFILE && len >= 8) {
                unsigned nl = get32(g_pay);
                if (nl < sizeof g_rx[0].name && 8 + nl <= len) {
                    memcpy(g_rx[g_nrx].name, g_pay + 4, nl); g_rx[g_nrx].name[sizeof g_rx[0].name - 1] = 0;
                    if (get32(g_pay + 4 + nl) == 4) g_rx[g_nrx].val = get32(g_pay + 8 + nl);
                    if (!strcmp(g_rx[g_nrx].name, "/tmp/screen_dpi")) g_dpi_file = g_rx[g_nrx].val;
                }
            }
            if (type == T_OPEN && len >= 12) { g_open[0] = get32(g_pay); g_open[1] = get32(g_pay + 4); g_open[2] = get32(g_pay + 8); }
            if (type == T_BOXSETTINGS) { unsigned k = len < sizeof g_box - 1 ? len : (unsigned)sizeof g_box - 1; memcpy(g_box, g_pay, k); g_box[k] = 0; }
            g_nrx++;
        }
        n++;
    }
}
static int count_cmd(unsigned v, int from) { int i, n = 0; for (i = from; i < g_nrx; i++) if (g_rx[i].type == T_COMMAND && g_rx[i].val == v) n++; return n; }
static int count_type(unsigned t, int from) { int i, n = 0; for (i = from; i < g_nrx; i++) if (g_rx[i].type == t) n++; return n; }
static int has_file(const char *name) { int i; for (i = 0; i < g_nrx; i++) if (g_rx[i].type == T_SENDFILE && !strcmp(g_rx[i].name, name)) return 1; return 0; }
static int cmd_seq_from(int from, const unsigned *want, int n)   /* commands appear in this order */
{
    int i, k = 0;
    for (i = from; i < g_nrx && k < n; i++) if (g_rx[i].type == T_COMMAND && g_rx[i].val == want[k]) k++;
    return k == n;
}

/* ---- consumer (what the native backend's thread would do), Annex-B for ffprobe ---- */
static FILE *g_dump; static volatile int g_cons_run = 1; static unsigned long g_cons_frames;
static void *consumer(void *u) {
    (void)u; av_packet p;
    while (g_cons_run) {
        if (!av_take(&p, 0)) { usleep(2000); continue; }
        if (p.kind == AV_CONFIG) {
            size_t sn = (size_t)p.data[6] << 8 | p.data[7], pn = (size_t)p.data[9 + sn] << 8 | p.data[10 + sn];
            static const unsigned char sc[4] = {0, 0, 0, 1};
            fwrite(sc, 1, 4, g_dump); fwrite(p.data + 8, 1, sn, g_dump); fwrite(sc, 1, 4, g_dump); fwrite(p.data + 11 + sn, 1, pn, g_dump);
        } else { size_t o = 0; while (o + 4 <= p.size) { size_t l = (size_t)p.data[o] << 24 | p.data[o+1] << 16 | p.data[o+2] << 8 | p.data[o+3];
                static const unsigned char sc[4] = {0, 0, 0, 1}; fwrite(sc, 1, 4, g_dump); fwrite(p.data + o + 4, 1, l, g_dump); o += 4 + l; } g_cons_frames++; }
        av_packet_free(&p);
    }
    return 0;
}

static unsigned char *slurp(const char *p, size_t *n) { FILE *f = fopen(p, "rb"); unsigned char *b; long s; if (!f) { perror(p); exit(1); } fseek(f, 0, SEEK_END); s = ftell(f); fseek(f, 0, SEEK_SET); b = malloc((size_t)s + 1); if (fread(b, 1, (size_t)s, f) != (size_t)s) exit(1); fclose(f); *n = (size_t)s; return b; }
/* next Annex-B start code (00 00 01 or 00 00 00 01) at or after i; *hl = its length */
static size_t next_sc(const unsigned char *b, size_t n, size_t i, int *hl)
{
    for (; i + 2 < n; i++) if (!b[i] && !b[i+1] && b[i+2] == 1) {
        if (i > 0 && !b[i-1]) { *hl = 4; return i - 1; }
        *hl = 3; return i;
    }
    *hl = 0; return n;
}

typedef struct { aa_transport_t *t; int stage; char sum[160]; } hu_arg;
static void *hu_thread(void *a) { hu_arg *h = a; h->stage = ccpa_session(h->t, hu_log, hu_st, h->sum, sizeof h->sum); return 0; }

static int send_clip(const unsigned char *v, size_t vn, int nframes, unsigned w, unsigned h)
{
    static unsigned char m[1 << 18];
    int hl, nhl, sent = 0;
    size_t pos = next_sc(v, vn, 0, &hl), start = pos;
    while (pos < vn && sent < nframes) {
        size_t nxt = next_sc(v, vn, pos + hl, &nhl); int type = v[pos + hl] & 31;
        if (type == 1 || type == 5) {                     /* one AU = SPS/PPS/SEI + one slice (x264) */
            size_t len = nxt - start;
            put32(m, w); put32(m + 4, h); put32(m + 8, 0); put32(m + 12, (unsigned)len); put32(m + 16, 0);
            memcpy(m + 20, v + start, len);
            dsend(T_VIDEO, m, (unsigned)(20 + len)); sent++;
            drain(8);
            start = nxt;
        }
        pos = nxt; hl = nhl;
    }
    return sent;
}

int main(int argc, char **argv)
{
    int sv[2], hufd, nframes = argc > 2 ? atoi(argv[2]) : 60, i, mark, sent;
    size_t vn; unsigned char *v; aa_transport_t t; hu_arg ha; pthread_t th, ct;
    if (argc < 2) { fprintf(stderr, "usage: fake_dongle clip.h264 [frames]\n"); return 1; }
    v = slurp(argv[1], &vn);
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, sv)) return 1;
    hufd = sv[0]; dfd = sv[1];
    t.ctx = &hufd; t.send = t_send; t.recv = t_recv;
    ha.t = &t;
    g_dump = fopen("consumer_out.h264", "wb");
    pthread_create(&ct, 0, consumer, 0);
    pthread_create(&th, 0, hu_thread, &ha);

    /* 1. start sequence (the delayed Wi-Fi connect comes after about 1 s) */
    drain(1600);
    { const unsigned want[] = {1000, 25, 7, 22};             /* wifiEnable, 5G, mic, audioTransferOn/Off */
      unsigned w2[] = {1000, 25, 7, 23};
      int usbaudio = access(AAP_CCPA_USBAUDIO_ON, F_OK) == 0;
      CHECK(g_bad_hdr == 0, "every HU message has a valid header (magic, ~type)");
      CHECK(count_type(T_OPEN, 0) == 1 && g_open[0] == 720 && g_open[1] == 480 && g_open[2] == 30,
            "Open %ux%u@%u (ccpa.txt asks 720 480 30)", g_open[0], g_open[1], g_open[2]);
      CHECK(g_dpi_file == 160, "screen_dpi file %u (ccpa.txt asks 160)", g_dpi_file);
      CHECK(has_file("/tmp/night_mode") && has_file("/tmp/hand_drive_mode") && has_file("/tmp/charge_mode") &&
            has_file("/etc/box_name") && has_file("/etc/android_work_mode"), "settings files sent");
      CHECK(strstr(g_box, "\"androidAutoSizeW\":720") && strstr(g_box, "\"androidAutoSizeH\":480"), "box settings: %s", g_box);
      CHECK(cmd_seq_from(0, usbaudio ? w2 : want, 4), "commands wifiEnable, wifi5G, mic, %s in order",
            usbaudio ? "audioTransferOff (USB audio)" : "audioTransferOn");
      CHECK(count_cmd(1002, 0) == 1, "wifiConnect after the first second"); }

    /* 2. the dongle answers, a CarPlay phone plugs in */
    { unsigned char o[12]; put32(o, 720); put32(o + 4, 480); put32(o + 8, 30); dsend(T_OPEN, o, 12); }
    dsend(T_SWVERSION, "2026.07.31.1733OHY", 18);
    { unsigned char p[8]; put32(p, 3); put32(p + 4, 1); dsend(T_PLUGGED, p, 8); }
    drain(200);
    CHECK(status_count("CarPlay: phone connected") == 1, "status: CarPlay phone connected");

    /* 3. video: High profile, CABAC, 8x8 transform, 4 refs (what CarPlay sends) */
    mark = g_nrx;
    sent = send_clip(v, vn, nframes, 720, 480);
    drain(300);
    CHECK(sent == nframes, "sent %d VideoData messages", sent);
    CHECK(count_cmd(12, mark) >= 1, "key frame request (command 12) after the video opened");
    CHECK(status_count("CarPlay running") == 1, "status: CarPlay running");

    /* 4. audio: a stream start command and 1024 bytes of 48 kHz stereo PCM */
    { unsigned char a[16 + 1024]; aring_hdr *ar = 0; int fd;
      put32(a, 1); put32(a + 4, 0); put32(a + 8, 1); a[12] = 1;        /* decodeType 1, cmd 1 = output start */
      dsend(T_AUDIO, a, 13);
      put32(a, 1); put32(a + 4, 0); put32(a + 8, 1);
      for (i = 0; i < 1024; i++) a[12 + i] = (unsigned char)(i * 7);
      dsend(T_AUDIO, a, 12 + 1024);
      drain(200);
      if (access(AAP_CCPA_USBAUDIO_ON, F_OK) == 0) {
          fd = shm_open(ARING_NAME, O_RDWR, 0666);
          if (fd >= 0) { ar = mmap(0, ARING_BYTES, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd); }
          CHECK(ar && ar != MAP_FAILED, "USB audio: /cicaa_audio ring exists");
          if (ar && ar != MAP_FAILED) {
              int same = ar->wpos[0] == 1024;
              for (i = 0; same && i < 1024; i++) same = aring_data(ar, 0)[i] == (unsigned char)(i * 7);
              CHECK(ar->magic == ARING_MAGIC && ar->active[0] == 1 && ar->codec0 == 1 && same,
                    "USB audio: 1024 PCM bytes in media channel 0 (wpos %u, active %u, codec %u)",
                    ar->wpos[0], ar->active[0], ar->codec0);
          }
      } }

    /* 5. iDrive -> CarPlay knob and buttons */
    mark = g_nrx;
    cicaa_input(CICAA_IN_REL, 65536, 2); cicaa_input(CICAA_IN_REL, 65536, -1);
    cicaa_input(CICAA_IN_KEY, 23, 1); cicaa_input(CICAA_IN_KEY, 23, 0);
    cicaa_input(CICAA_IN_KEY, 4, 1); cicaa_input(CICAA_IN_KEY, 4, 0);
    cicaa_input(CICAA_IN_KEY, 3, 1);
    drain(400);
    { const unsigned want[] = {101, 101, 100, 104, 105, 106, 200};
      CHECK(cmd_seq_from(mark, want, 7), "iDrive: right x2, left, select down/up, back, home");
      CHECK(count_cmd(106, mark) == 1, "key up events send nothing extra (one back)"); }

    /* 6. heartbeat every 2 s */
    drain(2300);
    /* real dongles drop the link without heartbeats: none early, no gap over 2.6 s from
       the HU's first message to now */
    { int hb = count_type(T_HEARTBEAT, 0), ok = hb >= 1;
      unsigned long long prev = g_nrx ? g_rx[0].t : now_ms(), maxgap = 0;
      for (i = 0; i < g_nrx; i++) if (g_rx[i].type == T_HEARTBEAT) {
          if (g_rx[i].t - prev > maxgap) maxgap = g_rx[i].t - prev;
          if (prev != g_rx[0].t && g_rx[i].t - prev < 1500) ok = 0;
          prev = g_rx[i].t; }
      if (now_ms() - prev > maxgap) maxgap = now_ms() - prev;
      CHECK(ok && maxgap <= 2600, "%d heartbeats, about 2 s apart (largest gap %llu ms)", hb, maxgap); }

    /* 7. unplug and plug again: video closes and reopens */
    dsend(T_UNPLUGGED, 0, 0); drain(200);
    CHECK(status_count("waiting for phone") >= 2, "status: waiting for phone again after unplug");
    { unsigned char p[8]; put32(p, 3); put32(p + 4, 1); dsend(T_PLUGGED, p, 8); }
    mark = g_nrx;
    sent = send_clip(v, vn, 10, 720, 480);
    drain(200);
    CHECK(count_cmd(12, mark) >= 1, "re-plug: video reopened (new key frame request)");

    /* 8. Disconnect button */
    mark = g_nrx;
    cicaa_input(CICAA_IN_BYEBYE, 0, 0);
    drain(500);
    CHECK(count_type(T_DISCONNECT_PHONE, mark) == 1, "Disconnect -> DisconnectPhone (0x0f)");
    shutdown(dfd, SHUT_RDWR);
    pthread_join(th, 0);
    usleep(100000);
    g_cons_run = 0; pthread_join(ct, 0); fclose(g_dump);
    CHECK(ha.stage == 3 && strstr(ha.sum, "disconnected by user"), "session result stage %d: %s", ha.stage, ha.sum);
    fprintf(stderr, "[DONGLE] consumer took %lu frames\n", g_cons_frames);
    fprintf(stderr, "[RESULT] ccpa_session stage=%d checks_failed=%d\n", ha.stage, g_fails);
    return g_fails ? 5 : 0;
}
