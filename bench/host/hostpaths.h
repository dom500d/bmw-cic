/* Forced include (-include hostpaths.h) for host builds: redirects every absolute CIC path to
 * a sandbox under HOSTROOT (passed with -DHOSTROOT="\"...\""). The repo header comes first;
 * its include guard keeps these overrides, and the derived macros (AAP_LOGS_ON = AAP_DIR
 * "/logs.on", ...) pick up the new AAP_DIR where they are used. No file in src/ is edited.
 *
 *   /mnt/hbdebug/aap            -> HOSTROOT/aap
 *   /dev/shmem/aap.stop, .seed  -> HOSTROOT/shmem/
 *   /mnt/EFS_RO/DSP/DM642/...   -> HOSTROOT/EFS_RO/DSP/DM642/...
 *   shm_open("/cicaa_live")     -> HOSTROOT/shmem/cicaa_live (a regular file)
 */
#ifndef BENCH_HOSTPATHS_H
#define BENCH_HOSTPATHS_H
#ifndef HOSTROOT
#error "build with -DHOSTROOT=\"/abs/path/to/sandbox\""
#endif
#include "aap_paths.h"
#undef AAP_DIR
#define AAP_DIR HOSTROOT "/aap"
#undef AAP_STOP
#define AAP_STOP HOSTROOT "/shmem/aap.stop"
#undef AAP_SEED
#define AAP_SEED HOSTROOT "/shmem/aap.seed"
#undef AAP_DSP_ORIG
#define AAP_DSP_ORIG HOSTROOT "/EFS_RO/DSP/DM642/dvd_dm642.bin"
/* File-backed "shm": macOS POSIX shm allows only one ftruncate per object, and both the ring
 * producer (libcicaa) and the consumer (cicaalive) call it. Linux /dev/shm would not need
 * this, but using files everywhere keeps the bench identical on both and lets tests inspect
 * the rings after a run. */
#include <sys/types.h>
int host_shm_open(const char *name, int oflag, ...);
#define shm_open host_shm_open
#endif
