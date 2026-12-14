/* Fake QNX calls for building dspload on a host (with the headers in bench/host/qnx/).
 * devctl and reboot only print; pathmgr_symlink becomes a plain symlink so `dspload on`
 * can be checked on disk. */
#include <stdio.h>
#include <unistd.h>

int devctl(int fd, int dcmd, void *data, unsigned n, int *info) {
    (void)data; (void)n; (void)info;
    printf("[fake devctl fd=%d dcmd=0x%x]\n", fd, dcmd);
    return 0;
}
int pathmgr_symlink(const char *path, const char *link) {
    printf("[fake pathmgr_symlink %s -> %s]\n", link, path);
    return symlink(path, link);
}
int pathmgr_unlink(const char *path) { return unlink(path); }
int sysmgr_reboot(void) { printf("[fake reboot]\n"); return 0; }
