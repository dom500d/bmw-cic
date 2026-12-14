#!/bin/ksh
# DSP DUMP stick for the BMW CIC HIGH. Runs from the USB stick like the installer
# (/fs/usb0/copie_scr.sh, encoded; plug the stick in after the CIC has fully
# started). Only acts when the stick has the AADSPDUMP folder.
#
# READ ONLY: copies the car's DSP firmware folder /mnt/EFS_RO/DSP to the stick
# (AADSPDUMP/DSP/) and logs how dev-dspipc loads it. Nothing on the CIC is written,
# nothing is installed, no reboot. Report: AADSPDUMP.TXT on the stick (it ends
# with DONE when the copy is complete).
# The copied files are BMW firmware: keep them private, never commit them.
PATH=/bin:/usr/bin:/sbin:/usr/sbin:/opt/bin:/mnt/EFS_RO/opt/bin:/mnt/EFS_RO/bin:/proc/boot
export PATH
USB=/fs/usb0
MARK="$USB/AADSPDUMP"
LOG="$USB/AADSPDUMP.TXT"
SRC=/mnt/EFS_RO/DSP
[ -d "$MARK" ] || exit 0
echo "AAPlugin DSP dump @VERSION@" > "$LOG" || exit 80
exec >> "$LOG" 2>&1
flush() { /bin/sync 2>/dev/null; sync 2>/dev/null; }
trap 'flush' EXIT
date 2>/dev/null

echo "== $SRC"
ls -lR "$SRC" || { echo "NO_DSP_FOLDER $SRC"; flush; exit 81; }

# Which CIC software family this is, from the DSP image size (sizes seen so far)
SZ=$(set -- $(ls -l "$SRC/DM642/dvd_dm642.bin" 2>/dev/null); echo "$5")
case "$SZ" in
2363004) echo "DSP_IMAGE_SIZE $SZ: SUPPORTED (CIC software C1A/C16A)";;
2356132) echo "DSP_IMAGE_SIZE $SZ: NOT SUPPORTED YET (CIC software C13)";;
2026684) echo "DSP_IMAGE_SIZE $SZ: NOT SUPPORTED (older CIC software)";;
*)       echo "DSP_IMAGE_SIZE ${SZ:-missing}: UNKNOWN image";;
esac

echo "== dev-dspipc (which image it loads)"
pidin arg 2>/dev/null | grep -i dsp
[ -f /etc/starter.cfg ] && grep -i dsp /etc/starter.cfg

# Optional, harmless: does a dspload built with the open-source toolchain (tools/qnxsh)
# run on this CIC? Only read-only modes; the copy in /tmp is removed afterwards.
if [ -f "$MARK/dspload" ]; then
 echo "== qnxsh dspload smoke test"
 T=/tmp/aap_qnxsh_test
 if cp "$MARK/dspload" "$T" && chmod 755 "$T"; then
  "$T" verify "$T" "$MARK/dspload"; echo "QNXSH_VERIFY rc=$?"       # want 0
  "$T" verify "$T" "$SRC/DM642/dvd_dm642.bin"; echo "QNXSH_DIFFER rc=$?"   # want 1
  "$T" linked /nonexistent; echo "QNXSH_LINKED rc=$?"                # want 1
  "$T"; echo "QNXSH_USAGE rc=$?"                                     # want usage line, 1
  rm -f "$T"
 else
  echo "QNXSH_COPY_FAILED"
 fi
 flush
fi

echo "== copy"
rm -rf "$MARK/DSP.part" "$MARK/DSP"
if cp -R "$SRC" "$MARK/DSP.part" && mv "$MARK/DSP.part" "$MARK/DSP"; then
 ls -lR "$MARK/DSP"
 echo "COPIED $SRC -> AADSPDUMP/DSP"
else
 rm -rf "$MARK/DSP.part"
 echo "COPY_FAILED (stick full or read error)"
 flush; exit 82
fi
flush
echo DONE
exit 0
