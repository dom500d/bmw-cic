/* Fake libdspipc for cicaalive on a host: accepts the MPEG/MRAE packets, splits the entries by the
   selected stream (prop 0x79/3 video, 0x79/4 audio) into video.es / audio.es + props.log, returns the
   buffer at once, reports AVP_EVENT_STARTED on Start and "Audio Pipe ES buffer is Full" + "StartRefClk"
   after 40 audio entries, so the clock starts as in the car. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <pthread.h>
#include <unistd.h>
typedef int (*cmd_cb)(void *ch, unsigned size, const unsigned char *data, void *user);
typedef int (*buf_cb)(void *ch, unsigned x, void *user);
typedef struct { int fd; unsigned char *ptr; int id; } dsp_mem;
typedef struct { int chan; cmd_cb cb; buf_cb bcb; void *user; } fch;
static fch g_dbg, g_cmd, g_strm; static unsigned char *g_mem; static FILE *fv, *fa, *fp; static int g_cur, g_aent, g_clk;
static void msg(fch *c, unsigned type, const char *text) {
    unsigned char m[256]; memset(m, 0, sizeof m); m[6] = text ? 0x01 : 0xe7;
    memcpy(m + 0x0c, &type, 4); if (text) strncpy((char *)m + 0x14, text, 200);
    c->cb(c, text ? 0x14 + (unsigned)strlen(text) + 1 : 0x18, m, c->user);
}
static void *started(void *u) { (void)u; usleep(50000); msg(&g_cmd, 4, 0); return 0; }
int dspipc_create(const char *path, void **h) { fprintf(stderr, "[DSP] create %s\n", path); *h = (void *)1;
    if (!fv) { fv = fopen("video.es", "wb"); fa = fopen("audio.es", "wb"); fp = fopen("props.log", "w"); } return 0; }
int dspipc_destroy(void **h) { *h = 0; if (fv) { fclose(fv); fclose(fa); fclose(fp); fv = 0; } return 0; }
int dspipc_alloc(void *h, unsigned size, dsp_mem *m) { (void)h; m->ptr = g_mem = calloc(1, size); m->id = 7; m->fd = -1; return 0; }
int dspipc_free(void *h, dsp_mem *m) { (void)h; free(m->ptr); m->ptr = 0; return 0; }
int dspipc_opencommandchannel_prio(void *h, int chan, cmd_cb cb, void *user, void **ch, int prio) {
    fch *c = chan == 0x15 ? &g_dbg : &g_cmd; (void)h; (void)prio; c->chan = chan; c->cb = cb; c->user = user; *ch = c; return 0; }
int dspipc_openstreamchannel_prio(void *h, int chan, cmd_cb m, buf_cb b, void *user, void **ch, int prio) {
    (void)h; (void)prio; g_strm.chan = chan; g_strm.cb = m; g_strm.bcb = b; g_strm.user = user; *ch = &g_strm; return 0; }
int dspipc_closechannel(void *ch) { (void)ch; return 0; }
int dspipc_drain(void *ch) { (void)ch; return 0; }
int dspipc_sendmessage(void *ch, unsigned size, void *m) {
    unsigned char *c = m; unsigned id = c[6] | c[7] << 8; pthread_t t; (void)ch; (void)size;
    fprintf(fp ? fp : stderr, "CMD 0x%x\n", id);
    if (id == 0xe1) { pthread_create(&t, 0, started, 0); pthread_detach(t); }
    return 0;
}
int dspipc_senddata(void *ch, void *desc) {
    unsigned char *p = g_mem; uint32_t n, i; (void)ch; (void)desc;
    if (memcmp(p, "MPEG", 4)) { fprintf(stderr, "[DSP] bad packet\n"); return -1; }
    memcpy(&n, p + 0x8010, 4);
    for (i = 0; i < n; i++) {
        uint32_t a, b; memcpy(&a, p + 0x8024 + 8 * i, 4); memcpy(&b, p + 0x8024 + 8 * i + 4, 4);
        if (b & 0x80000000u) { unsigned type = (b >> 24) & 0x7f, sub = b & 0xffffff;
            if (type == 121 && (sub == 3 || sub == 4)) g_cur = sub;
            else fprintf(fp, "PROP %u/0x%x = 0x%08x (stream %d)\n", type, sub, a, g_cur);
        } else {
            fwrite(p + 8 + a, 1, b, g_cur == 4 ? fa : fv);
            if (g_cur == 4) fprintf(fp, "AUDIO_ENTRY %u\n", b);
            if (g_cur == 4 && ++g_aent == 40 && !g_clk) { g_clk = 1; msg(&g_dbg, 2, "Audio Pipe ES buffer is Full"); msg(&g_dbg, 2, "AVPipeReady StartRefClk"); }
        }
    }
    g_strm.bcb(&g_strm, 0, g_strm.user);       /* buffer returned at once */
    return 0;
}
