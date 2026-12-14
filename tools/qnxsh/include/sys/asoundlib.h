#ifndef QNXSH_SYS_ASOUNDLIB_H
#define QNXSH_SYS_ASOUNDLIB_H
/* QNX 6.3 io-audio client API (libasound.so.2): only what src/libcicaa/aa_mic.h uses.
 *
 * Every value and offset was read from upstream 1.1.2 libcicaa.so (built with QNX's own
 * <sys/asoundlib.h> from the same aa_mic.h): voice_thread() 0x39140 (playback) and
 * mic_thread() 0x39c14 (capture). Bytes the code never touches are reserved padding
 * (__qnxsh_*): their QNX names and types are NOT verified, so they are not offered.
 * The sub-structures (format, buf.block) are declared only as far as verified; their QNX type
 * names (snd_pcm_format_t...) are deliberately not provided. Sizes are enforced at the end. */
#include <_qnx.h>

typedef struct snd_pcm snd_pcm_t;      /* opaque handle */

/* checked: snd_pcm_open(&pcm, 0, 1, 1) for playback device 1; snd_pcm_open(&pcm, 0, 0, 2)
   for capture device 0 */
#define SND_PCM_OPEN_PLAYBACK 1
#define SND_PCM_OPEN_CAPTURE  2
/* checked: params/setup/status .channel = 0 (playback) / 1 (capture);
   snd_pcm_plugin_prepare(pcm, 0) / (pcm, 1) */
#define SND_PCM_CHANNEL_PLAYBACK 0
#define SND_PCM_CHANNEL_CAPTURE  1
/* checked: params.mode (+4) = 1 */
#define SND_PCM_MODE_BLOCK 1
/* checked: params.format.format (+28) = 4 in both threads (voices +36 is 1 / 4) */
#define SND_PCM_SFMT_S16_LE 4
/* checked: params +472 and +476 are both 1. The source sets start_mode then stop_mode; both
   values are 1, so the order of the two fields cannot be told from the binary (nor matter). */
#define SND_PCM_START_DATA 1
#define SND_PCM_STOP_STOP  1
/* checked: snd_pcm_plugin_set_disable(pcm, 2) in both threads */
#define PLUGIN_DISABLE_MMAP 2

/* The verified head of QNX's snd_pcm_format_t: interleave is bit 0 of the first word
   (`or #1` on the word at params+24 after the memset), then format, rate, voices (32-bit). */
struct __qnxsh_snd_pcm_format_head {
    unsigned int interleave:1;          /* +0 bit 0 */
    int format;                         /* +4 */
    int rate;                           /* +8 */
    int voices;                         /* +12 */
};

/* checked: memset(&pp, 0, 0x2f0 = 752) in both threads; stores: channel +0, mode +4,
   format at +24 (interleave bit +24, format +28, rate +32 = 16000, voices +36),
   start_mode +472, stop_mode +476, buf.block.frag_size +488 (1024 / 2048),
   frags_min +492 (1), frags_max +496 (12 / -1). */
typedef struct snd_pcm_channel_params {
    int channel;                                   /* 0 */
    int mode;                                      /* 4 */
    unsigned char __qnxsh_unverified_8[16];        /* 8 */
    struct __qnxsh_snd_pcm_format_head format;     /* 24 */
    unsigned char __qnxsh_unverified_40[432];      /* 40 */
    int start_mode;                                /* 472 */
    int stop_mode;                                 /* 476 */
    unsigned char __qnxsh_unverified_480[8];       /* 480 */
    union {
        struct { int frag_size, frags_min, frags_max; } block;   /* 488, 492, 496 */
        unsigned char __qnxsh_unverified_buf[12];
    } buf;
    unsigned char __qnxsh_unverified_500[252];     /* 500 */
} snd_pcm_channel_params_t;                        /* 752 */

/* checked: memset(&su, 0, 0x2d8 = 728); su.channel = 0/1 at +0 before
   snd_pcm_plugin_setup(); afterwards frag_size is read at +456, and the capture log reads
   format.format +12, format.rate +16, format.voices +20 (format head at +8). */
typedef struct snd_pcm_channel_setup {
    int channel;                                   /* 0 */
    unsigned char __qnxsh_unverified_4[4];         /* 4 */
    struct __qnxsh_snd_pcm_format_head format;     /* 8 */
    unsigned char __qnxsh_unverified_24[432];      /* 24 */
    union {
        struct { int frag_size; } block;           /* 456 */
        unsigned char __qnxsh_unverified_buf[4];
    } buf;
    unsigned char __qnxsh_unverified_460[268];     /* 460 */
} snd_pcm_channel_setup_t;                         /* 728 */

/* checked: memset(&st, 0, 0xb8 = 184); st.channel = 1 at +0; the MICDBG log reads status at
   +8 and overrun at +48 (32-bit). */
typedef struct snd_pcm_channel_status {
    int channel;                                   /* 0 */
    unsigned char __qnxsh_unverified_4[4];         /* 4 */
    int status;                                    /* 8 */
    unsigned char __qnxsh_unverified_12[36];       /* 12 */
    int overrun;                                   /* 48 */
    unsigned char __qnxsh_unverified_52[132];      /* 52 */
} snd_pcm_channel_status_t;                        /* 184 */

/* Functions (libasound.so.2; upstream imports exactly these). */
int snd_pcm_open(snd_pcm_t **handle, int card, int device, int mode);
int snd_pcm_close(snd_pcm_t *handle);
int snd_pcm_plugin_set_disable(snd_pcm_t *handle, unsigned int plugins);
int snd_pcm_plugin_params(snd_pcm_t *handle, snd_pcm_channel_params_t *params);
int snd_pcm_plugin_prepare(snd_pcm_t *handle, int channel);
int snd_pcm_plugin_setup(snd_pcm_t *handle, snd_pcm_channel_setup_t *setup);
int snd_pcm_plugin_status(snd_pcm_t *handle, snd_pcm_channel_status_t *status);
ssize_t snd_pcm_plugin_write(snd_pcm_t *handle, const void *buffer, size_t size);
ssize_t snd_pcm_plugin_read(snd_pcm_t *handle, void *buffer, size_t size);
int snd_pcm_plugin_playback_drain(snd_pcm_t *handle);

/* The build refuses a layout that differs from the evidence above. */
#define __QNXSH_ASND_AT(t, m, o) typedef char __qnxsh_asnd_##t##_##o[(__builtin_offsetof(t, m) == (o)) ? 1 : -1]
typedef char __qnxsh_asnd_params[(sizeof(snd_pcm_channel_params_t) == 752) ? 1 : -1];
typedef char __qnxsh_asnd_setup[(sizeof(snd_pcm_channel_setup_t) == 728) ? 1 : -1];
typedef char __qnxsh_asnd_status[(sizeof(snd_pcm_channel_status_t) == 184) ? 1 : -1];
__QNXSH_ASND_AT(snd_pcm_channel_params_t, mode, 4);
__QNXSH_ASND_AT(snd_pcm_channel_params_t, format.format, 28);
__QNXSH_ASND_AT(snd_pcm_channel_params_t, format.rate, 32);
__QNXSH_ASND_AT(snd_pcm_channel_params_t, format.voices, 36);
__QNXSH_ASND_AT(snd_pcm_channel_params_t, start_mode, 472);
__QNXSH_ASND_AT(snd_pcm_channel_params_t, stop_mode, 476);
__QNXSH_ASND_AT(snd_pcm_channel_params_t, buf.block.frag_size, 488);
__QNXSH_ASND_AT(snd_pcm_channel_params_t, buf.block.frags_min, 492);
__QNXSH_ASND_AT(snd_pcm_channel_params_t, buf.block.frags_max, 496);
__QNXSH_ASND_AT(snd_pcm_channel_setup_t, format.format, 12);
__QNXSH_ASND_AT(snd_pcm_channel_setup_t, format.rate, 16);
__QNXSH_ASND_AT(snd_pcm_channel_setup_t, format.voices, 20);
__QNXSH_ASND_AT(snd_pcm_channel_setup_t, buf.block.frag_size, 456);
__QNXSH_ASND_AT(snd_pcm_channel_status_t, status, 8);
__QNXSH_ASND_AT(snd_pcm_channel_status_t, overrun, 48);
#undef __QNXSH_ASND_AT
#endif
