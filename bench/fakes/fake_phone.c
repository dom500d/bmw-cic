/* Host smoke test for libcicaa (CICAA_HOST_TEST): aa_session() <-> in-process fake phone
 * over a socketpair. The fake phone is a TLS server (mbed TLS, same config) that runs
 * version -> TLS -> AUTH -> SD -> video channel -> N H.264 AUs -> speech PCM -> input -> ByeBye.
 * Usage: fake_phone hu.crt hu.key phone.crt phone.key clip.h264 [consumer:0|1] [nframes] */
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <poll.h>
#include <pthread.h>
#include <sys/socket.h>
#include "aa_core.h"
#include "aa_video.h"
#include "aap_paths.h"
#include "mbedtls/ssl.h"
#include "mbedtls/entropy.h"
#include "mbedtls/ctr_drbg.h"
#include "mbedtls/x509_crt.h"
#include "mbedtls/pk.h"
#include "mbedtls/error.h"

int cicaa_input(int kind, int code, int value);
int cicaa_entropy(void *d, unsigned char *o, size_t n, size_t *olen);
/* cicaa.c needs these; the host transport is ours */
int aa_usb_open(aa_log_fn lg, aa_status_fn st, int w, aa_transport_t *t) { (void)lg; (void)st; (void)w; (void)t; return -1; }
int aa_usb_open2(aa_log_fn lg, aa_status_fn st, int w, int c, aa_transport_t *t) { (void)lg; (void)st; (void)w; (void)c; (void)t; return -1; }
void aa_usb_close(void) {}

static void hu_log(const char *f, ...) { va_list a; va_start(a, f); fprintf(stderr, "[HU] "); vfprintf(stderr, f, a); fputc('\n', stderr); va_end(a); }
static void hu_st(const char *s) { fprintf(stderr, "[HU STATUS] %s\n", s); }

/* ---- HU transport: fd with poll timeout ---- */
static int t_send(void *c, const unsigned char *b, int n) { int fd = *(int *)c, d = 0; while (d < n) { int w = (int)write(fd, b + d, n - d); if (w <= 0) return -1; d += w; } return n; }
static int t_recv(void *c, unsigned char *b, int n, int ms) {
    int fd = *(int *)c; struct pollfd p = {fd, POLLIN, 0};
    int r = poll(&p, 1, ms); if (r == 0) return 0; if (r < 0) return -1;
    r = (int)read(fd, b, n); return r > 0 ? r : -1;
}

/* ---- phone side ---- */
static int pfd;
static mbedtls_ssl_context ps; static int penc;
static unsigned char tin[1 << 18]; static size_t tin_r, tin_w;
static unsigned char tout[1 << 18]; static size_t tout_n;
static int bsend(void *c, const unsigned char *b, size_t n) { (void)c; memcpy(tout + tout_n, b, n); tout_n += n; return (int)n; }
static int brecv(void *c, unsigned char *b, size_t n) { (void)c; size_t av = tin_w - tin_r; if (!av) return MBEDTLS_ERR_SSL_WANT_READ; if (n > av) n = av; memcpy(b, tin + tin_r, n); tin_r += n; if (tin_r == tin_w) tin_r = tin_w = 0; return (int)n; }
static void wr(const unsigned char *b, size_t n) { size_t d = 0; while (d < n) { ssize_t w = write(pfd, b + d, n - d); if (w <= 0) { perror("phone write"); exit(2); } d += (size_t)w; } }
static void frame(int ch, int fl, const unsigned char *p, size_t n, unsigned total) {
    unsigned char h[8]; size_t hl = 4;
    h[0] = (unsigned char)ch; h[1] = (unsigned char)fl; h[2] = (unsigned char)(n >> 8); h[3] = (unsigned char)n;
    if ((fl & 3) == 1) { h[4] = total >> 24; h[5] = total >> 16; h[6] = total >> 8; h[7] = total; hl = 8; }
    wr(h, hl); wr(p, n);
}
/* send msg (id + body); encrypted per fragment once penc */
static void psend(int ch, int ctrl, int id, const unsigned char *body, size_t n) {
    static unsigned char m[1 << 18]; size_t tot = n + 2, off = 0;
    m[0] = id >> 8; m[1] = id; if (n) memcpy(m + 2, body, n);
    while (off < tot) {
        size_t k = tot - off > 16000 ? 16000 : tot - off;
        int fl = (off == 0 ? 1 : 0) | (off + k == tot ? 2 : 0) | (ctrl ? 4 : 0);
        if (penc) { tout_n = 0; if (mbedtls_ssl_write(&ps, m + off, k) != (int)k) { fprintf(stderr, "phone ssl_write fail\n"); exit(2); } frame(ch, fl | 8, tout, tout_n, (unsigned)tot); tout_n = 0; }
        else frame(ch, fl, m + off, k, (unsigned)tot);
        off += k;
    }
}
/* read one HU message; returns 1 ok, 0 timeout */
static unsigned char rx[1 << 18]; static size_t rxn; static unsigned char msg[1 << 18]; static size_t msgn; static int mch;
static int precv(int ms) {
    msgn = 0;
    for (;;) {
        while (rxn >= 4) {
            int ch = rx[0], fl = rx[1]; size_t sz = (size_t)rx[2] << 8 | rx[3], hdr = (fl & 3) == 1 ? 8 : 4;
            if (rxn < hdr + sz) break;
            if (fl & 8) {
                memcpy(tin + tin_w, rx + hdr, sz); tin_w += sz;
                for (;;) { int r = mbedtls_ssl_read(&ps, msg + msgn, sizeof msg - msgn); if (r > 0) { msgn += (size_t)r; continue; } if (r == MBEDTLS_ERR_SSL_WANT_READ) break; fprintf(stderr, "phone decrypt -0x%x\n", -r); exit(2); }
            } else { memcpy(msg + msgn, rx + hdr, sz); msgn += sz; }
            memmove(rx, rx + hdr + sz, rxn - hdr - sz); rxn -= hdr + sz; mch = ch;
            if (fl & 2) return 1;
        }
        { struct pollfd p = {pfd, POLLIN, 0}; int r = poll(&p, 1, ms); if (r <= 0) return 0;
          r = (int)read(pfd, rx + rxn, sizeof rx - rxn); if (r <= 0) return 0; rxn += (size_t)r; }
    }
}
static int mid(void) { return msgn >= 2 ? msg[0] << 8 | msg[1] : -1; }
static void expect(int ch, int id, const char *what) {
    for (int i = 0; i < 50; i++) { if (!precv(200)) continue;
        fprintf(stderr, "[PHONE] rx ch=%d id=0x%04x len=%zu\n", mch, mid(), msgn - 2);
        if (mch == ch && mid() == id) return; }
    fprintf(stderr, "[PHONE] FAIL waiting for %s\n", what); exit(3);
}

/* ---- consumer (what av_native_start's thread would do), writes Annex-B for ffprobe ---- */
static FILE *g_dump; static volatile int g_cons_run = 1; static unsigned long g_cons_frames;
static void *consumer(void *u) {
    (void)u; av_packet p;
    while (g_cons_run) {
        if (!av_take(&p, 0)) { usleep(2000); continue; }
        if (p.kind == AV_CONFIG) { /* avcC -> Annex-B SPS/PPS */
            size_t sn = (size_t)p.data[6] << 8 | p.data[7], pn = (size_t)p.data[9 + sn] << 8 | p.data[10 + sn];
            static const unsigned char sc[4] = {0, 0, 0, 1};
            fwrite(sc, 1, 4, g_dump); fwrite(p.data + 8, 1, sn, g_dump); fwrite(sc, 1, 4, g_dump); fwrite(p.data + 11 + sn, 1, pn, g_dump);
        } else { size_t o = 0; while (o + 4 <= p.size) { size_t l = (size_t)p.data[o] << 24 | p.data[o+1] << 16 | p.data[o+2] << 8 | p.data[o+3];
                static const unsigned char sc[4] = {0, 0, 0, 1}; fwrite(sc, 1, 4, g_dump); fwrite(p.data + o + 4, 1, l, g_dump); o += 4 + l; } g_cons_frames++; }
        av_packet_free(&p);
    }
    return 0;
}

static unsigned char *slurp(const char *p, size_t *n) { FILE *f = fopen(p, "rb"); unsigned char *b; long s; if (!f) { perror(p); exit(1); } fseek(f, 0, SEEK_END); s = ftell(f); fseek(f, 0, SEEK_SET); b = malloc((size_t)s + 1); fread(b, 1, (size_t)s, f); b[s] = 0; fclose(f); *n = (size_t)s + 1; return b; }
static size_t next_sc(const unsigned char *b, size_t n, size_t i) { for (; i + 3 < n; i++) if (!b[i] && !b[i+1] && !b[i+2] && b[i+3] == 1) return i; return n; }

typedef struct { aa_transport_t *t; aa_pki_t *pki; int stage; char sum[160]; } hu_arg;
static void *hu_thread(void *a) { hu_arg *h = a; h->stage = aa_session(h->t, h->pki, hu_log, hu_st, h->sum, sizeof h->sum); return 0; }

int main(int argc, char **argv) {
    int sv[2], hufd, use_cons = argc > 6 ? atoi(argv[6]) : 1, nframes = argc > 7 ? atoi(argv[7]) : 60, rc, i;
    size_t cn, kn, pcn, pkn, vn; aa_pki_t pki; aa_transport_t t; hu_arg ha; pthread_t th, ct;
    if (argc < 6) { fprintf(stderr, "usage\n"); return 1; }
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, sv)) return 1;
    hufd = sv[0]; pfd = sv[1];
    pki.crt = slurp(argv[1], &cn); pki.crt_len = cn; pki.key = slurp(argv[2], &kn); pki.key_len = kn; pki.origin = "test";
    t.ctx = &hufd; t.send = t_send; t.recv = t_recv;
    ha.t = &t; ha.pki = &pki;
    pthread_create(&th, 0, hu_thread, &ha);

    /* phone TLS server */
    mbedtls_entropy_context ent; mbedtls_ctr_drbg_context rng; mbedtls_x509_crt pc; mbedtls_pk_context pk; mbedtls_ssl_config cfg;
    const unsigned char *pcrt = slurp(argv[3], &pcn), *pkey = slurp(argv[4], &pkn);
    mbedtls_entropy_init(&ent); mbedtls_ctr_drbg_init(&rng); mbedtls_x509_crt_init(&pc); mbedtls_pk_init(&pk); mbedtls_ssl_config_init(&cfg); mbedtls_ssl_init(&ps);
    mbedtls_entropy_add_source(&ent, cicaa_entropy, 0, 32, MBEDTLS_ENTROPY_SOURCE_STRONG);
    if ((rc = mbedtls_ctr_drbg_seed(&rng, mbedtls_entropy_func, &ent, (const unsigned char *)"phone", 5))) { fprintf(stderr, "drbg %x\n", -rc); return 1; }
    if ((rc = mbedtls_x509_crt_parse(&pc, pcrt, pcn)) || (rc = mbedtls_pk_parse_key(&pk, pkey, pkn, 0, 0, mbedtls_ctr_drbg_random, &rng))) { fprintf(stderr, "phone pki -0x%x\n", -rc); return 1; }
    mbedtls_ssl_config_defaults(&cfg, MBEDTLS_SSL_IS_SERVER, MBEDTLS_SSL_TRANSPORT_STREAM, MBEDTLS_SSL_PRESET_DEFAULT);
    mbedtls_ssl_conf_authmode(&cfg, MBEDTLS_SSL_VERIFY_OPTIONAL);   /* request the HU certificate like a phone does */
    mbedtls_ssl_conf_rng(&cfg, mbedtls_ctr_drbg_random, &rng);
    mbedtls_ssl_conf_own_cert(&cfg, &pc, &pk);
    mbedtls_ssl_setup(&ps, &cfg); mbedtls_ssl_set_bio(&ps, 0, bsend, brecv, 0);

    expect(0, 1, "VERSION_REQUEST");
    { unsigned char v[6] = {0, 1, 0, 7, 0, 0}; psend(0, 0, 2, v, 6); }
    for (i = 0; i < 40; i++) {
        rc = mbedtls_ssl_handshake(&ps);
        if (tout_n) { psend(0, 0, 3, tout, tout_n); tout_n = 0; }
        if (rc == 0) break;
        if (rc != MBEDTLS_ERR_SSL_WANT_READ) { char e[100]; mbedtls_strerror(rc, e, sizeof e); fprintf(stderr, "[PHONE] TLS fail %s\n", e); return 4; }
        expect(0, 3, "SSL_HANDSHAKE"); memcpy(tin + tin_w, msg + 2, msgn - 2); tin_w += msgn - 2;
    }
    { const mbedtls_x509_crt *peer = mbedtls_ssl_get_peer_cert(&ps); char s[160] = "(none)"; if (peer) mbedtls_x509_dn_gets(s, sizeof s, &peer->subject);
      fprintf(stderr, "[PHONE] TLS OK %s, HU cert: %s\n", mbedtls_ssl_get_ciphersuite(&ps), s); }
    expect(0, 4, "AUTH_COMPLETE"); penc = 1;
    psend(0, 0, 5, 0, 0);                                     /* SD request (empty) */
    expect(0, 6, "SERVICE_DISCOVERY_RESPONSE");
    fprintf(stderr, "[PHONE] SD response %zu bytes\n", msgn - 2);
    { unsigned char o[4] = {0x08, 0, 0x10, 3}; psend(3, 1, 7, o, 4); } expect(3, 8, "video CHANNEL_OPEN_RESPONSE");
    { unsigned char s[2] = {0x08, 3}; psend(3, 0, 0x8000, s, 2); } expect(3, 0x8003, "video SETUP_RESPONSE");
    if (use_cons) { g_dump = fopen("consumer_out.h264", "wb"); pthread_create(&ct, 0, consumer, 0); }
    { unsigned char s[4] = {0x08, 1, 0x10, 0}; psend(3, 0, 0x8001, s, 4); }
    /* AUs: group NALs until a VCL NAL (single slice per frame from x264) */
    { unsigned char *v = slurp(argv[5], &vn); size_t pos = next_sc(v, vn - 1, 0), start = pos; int sent = 0, acks = 0; unsigned long long ts = 1000000;
      vn -= 1;
      while (pos < vn && sent < nframes) {
          size_t nxt = next_sc(v, vn, pos + 4); int type = v[pos + 4] & 31;
          if (type == 1 || type == 5) {
              static unsigned char m[1 << 18]; size_t len = nxt - start;
              for (i = 0; i < 8; i++) m[i] = (unsigned char)(ts >> (56 - 8 * i));
              memcpy(m + 8, v + start, len); psend(3, 0, 0x0000, m, 8 + len); sent++; ts += 33333;
              while (precv(15)) { if (mch == 3 && mid() == 0x8004) acks++; else fprintf(stderr, "[PHONE] rx ch=%d id=0x%04x\n", mch, mid()); }
              start = nxt;
          }
          pos = nxt;
      }
      for (i = 0; i < 20 && precv(50); i++) if (mch == 3 && mid() == 0x8004) acks++;
      fprintf(stderr, "[PHONE] video: sent %d AUs, got %d ACKs, consumer took %lu frames\n", sent, acks, g_cons_frames); }
    /* speech channel 5: open, setup, start, 3200 bytes PCM */
    { unsigned char o[4] = {0x08, 0, 0x10, 5}; psend(5, 1, 7, o, 4); } expect(5, 8, "ch5 CHANNEL_OPEN_RESPONSE");
    { unsigned char s[2] = {0x08, 0}; psend(5, 0, 0x8000, s, 2); } expect(5, 0x8003, "ch5 SETUP_RESPONSE");
    { unsigned char s[4] = {0x08, 2, 0x10, 0}; psend(5, 0, 0x8001, s, 4); }
    { static unsigned char m[8 + 3200]; memset(m, 0, sizeof m); for (i = 0; i < 1600; i++) { short x = (short)((i % 32) * 1000 - 16000); m[8 + 2*i] = (unsigned char)x; m[9 + 2*i] = (unsigned char)(x >> 8); }
      psend(5, 0, 0x0000, m, sizeof m); } expect(5, 0x8004, "ch5 AV_ACK");
    /* iDrive: rotary +2 and DPAD_CENTER down/up via the plugin API */
    cicaa_input(CICAA_IN_REL, 65536, 2); cicaa_input(CICAA_IN_KEY, 23, 1); cicaa_input(CICAA_IN_KEY, 23, 0);
    for (i = 0; i < 3; i++) { expect(1, 0x8001, "InputEventIndication"); fprintf(stderr, "[PHONE] input body %zu bytes\n", msgn - 2); }
    cicaa_input(CICAA_IN_BYEBYE, 0, 0);
    expect(0, 0x0f, "SHUTDOWN_REQUEST (ByeBye)");
    psend(0, 0, 0x10, 0, 0);
    pthread_join(th, 0);
    g_cons_run = 0; if (use_cons) { pthread_join(ct, 0); fclose(g_dump); }
    fprintf(stderr, "[RESULT] aa_session stage=%d summary=%s\n", ha.stage, ha.sum);
    return ha.stage == 7 ? 0 : 5;
}
