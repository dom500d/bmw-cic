#!/usr/bin/env bash
# Host test bench: builds the project's own code for this machine (macOS or Linux) with
# fakes at the hardware seams, runs every test, prints PASS/FAIL. Nothing in src/ is edited:
# the seams are -DCICAA_HOST_TEST, a forced include (host/hostpaths.h) and link-time fakes.
#
#   bench/run.sh                 build + run all tests
#   bench/run.sh aa_session ...  build + run only the named tests
#   bench/run.sh --list          list the tests
#
# Output goes to out/bench/ (git-ignored): logs/<test>.log, work/<test>/ artefacts.
# Needs: cc/c++ (clang or gcc), python3, openssl, ksh (installer test), and ffprobe
# (optional: without it the decode checks are skipped). mbed TLS comes from the
# third_party/mbedtls submodule (or MBEDTLS_DIR).
set -u

BENCH=$(cd "$(dirname "$0")" && pwd)
REPO=$(dirname "$BENCH")
OUT=${BENCH_OUT:-$REPO/out/bench}
ROOT=$OUT/root            # sandbox for libcicaa + cicaalive (/mnt/hbdebug/aap, /dev/shmem)
INST=$OUT/inst            # sandbox for dspload + installer (fake CIC + USB stick)
BIN=$OUT/bin
MBED=${MBEDTLS_DIR:-$REPO/third_party/mbedtls}
CC=${CC:-cc}
CXX=${CXX:-c++}
CLIP=$BENCH/fixtures/aa_800x480_baseline.h264
TESTS=(aa_session carplay cicaalive dspload dspload_shim installer dspdump shimstick plugin_state encdec dsptools dspshim qnxsh)

if [ "${1:-}" = "--list" ]; then printf '%s\n' "${TESTS[@]}"; exit 0; fi
[ $# -gt 0 ] && TESTS=("$@")

mkdir -p "$OUT/logs" "$OUT/work" "$BIN"
have() { command -v "$1" >/dev/null 2>&1; }
note() { printf '%s\n' "$*"; }

# ---------------------------------------------------------------- build
build() {
    local log=$OUT/logs/build.log
    : > "$log"
    note "build -> $OUT"
    if [ ! -f "$MBED/library/ssl_tls.c" ]; then
        note "mbed TLS missing: git submodule update --init third_party/mbedtls"; return 1
    fi
    local SRC=$REPO/src
    local HOSTF=(-include "$BENCH/host/hostpaths.h")
    local CF=(-std=gnu99 -g -O1 -Wall -I"$SRC/libcicaa" -I"$SRC/common")
    {
        python3 "$BENCH/host/build_libcicaa.py" --out "$OUT/libcicaa" --hostroot "$ROOT" --mbedtls "$MBED" &&
        $CC "${CF[@]}" -I"$MBED/include" "-DMBEDTLS_CONFIG_FILE=<cicaa_config.h>" \
            "${HOSTF[@]}" "-DHOSTROOT=\"$ROOT\"" \
            "$BENCH/fakes/fake_phone.c" "$OUT/libcicaa/libcicaa_host.a" -lpthread -o "$BIN/fake_phone" &&
        $CC "${CF[@]}" "${HOSTF[@]}" "-DHOSTROOT=\"$ROOT\"" \
            "$BENCH/fakes/fake_dongle.c" "$OUT/libcicaa/libcicaa_host.a" -lpthread -o "$BIN/fake_dongle" &&
        # -Wno-pointer-to-int-cast: the crash handler logs si_addr as 32 bits (fine on the SH4)
        $CC "${CF[@]}" -Wno-pointer-to-int-cast -I"$SRC/cicaalive" "${HOSTF[@]}" "-DHOSTROOT=\"$ROOT\"" \
            "$SRC/cicaalive/cicaalive.c" "$BENCH/fakes/fake_dspipc.c" "$BENCH/host/host_shm.c" \
            -lpthread -o "$BIN/cicaalive_host" &&
        $CC "${CF[@]}" "${HOSTF[@]}" "-DHOSTROOT=\"$ROOT\"" \
            "$BENCH/fakes/ringfeed.c" "$SRC/libcicaa/aa_video.c" "$SRC/libcicaa/aa_video_native.c" \
            "$BENCH/host/host_shm.c" -lpthread -o "$BIN/ringfeed" &&
        $CC "${CF[@]}" -I"$BENCH/host/qnx" "${HOSTF[@]}" "-DHOSTROOT=\"$INST\"" \
            "$SRC/dspload/dspload.c" "$BENCH/fakes/fake_qnx.c" -o "$BIN/dspload_host" &&
        $CXX -std=c++11 -g -O1 -Wall -fno-exceptions -fno-rtti -I"$SRC/plugin" -I"$SRC/common" \
            "$BENCH/tests/test_plugin_state.cpp" -o "$BIN/test_plugin_state"
    } >> "$log" 2>&1
    local rc=$?
    if [ $rc -ne 0 ]; then note "BUILD FAILED (see $log)"; tail -20 "$log"; return 1; fi
    if grep -q 'warning:' "$log"; then note "build ok, with warnings (see $log)"; else note "build ok"; fi
    # throwaway identities: the fake phone does not check the HU certificate, and libcicaa
    # accepts any phone certificate, so the bench never needs the real head-unit key
    if [ ! -f "$OUT/certs/hu.crt" ]; then
        mkdir -p "$OUT/certs"
        ( cd "$OUT/certs" &&
          openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/O=bench/CN=bench-head-unit" \
              -keyout hu.key -out hu.crt &&
          { openssl rsa -in hu.key -traditional -out hu.key 2>/dev/null || true; } &&
          openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=fake-phone" \
              -keyout phone.key -out phone.crt ) >> "$log" 2>&1 || { note "openssl failed (see $log)"; return 1; }
    fi
}

# ---------------------------------------------------------------- helpers
fail() { echo "CHECK FAILED: $*"; return 1; }
expect_in() {   # expect_in FILE PATTERN [description]
    grep -q -- "$2" "$1" || fail "${3:-'$2' not in $(basename "$1")}"
}
decode_frames() {   # decode_frames FILE -> prints frame count, 0 on error
    ffprobe -v error -count_frames -select_streams v:0 \
        -show_entries stream=nb_read_frames -of csv=p=0 "$1" 2>/dev/null | tr -d ',\n' || true
}
fresh_root() { rm -rf "$ROOT"; mkdir -p "$ROOT/aap/logs" "$ROOT/shmem"; }

# ---------------------------------------------------------------- tests
# Full AA session: libcicaa (host mode) <-> in-process fake phone over a socketpair.
# version -> TLS 1.2 -> service discovery -> 60 H.264 AUs -> speech PCM -> iDrive input -> ByeBye.
t_aa_session() {
    fresh_root
    "$BIN/fake_phone" "$OUT/certs/hu.crt" "$OUT/certs/hu.key" "$OUT/certs/phone.crt" "$OUT/certs/phone.key" \
        "$CLIP" 1 60 > session.log 2>&1
    local rc=$?
    cat session.log
    [ $rc -eq 0 ] || fail "fake_phone exit $rc" || return 1
    expect_in session.log 'TLS_OK TLSv1.2' || return 1
    expect_in session.log 'tx SERVICE_DISCOVERY_RESPONSE' || return 1
    expect_in session.log 'video: sent 60 AUs, got 60 ACKs' "not every video AU was ACKed" || return 1
    expect_in session.log 'RESULT\] aa_session stage=7' || return 1
    if have ffprobe; then
        local n; n=$(decode_frames consumer_out.h264)
        echo "decoded frames: ${n:-0}"
        [ "${n:-0}" -ge 59 ] || fail "consumer stream decodes ${n:-0} frames" || return 1
    else echo "ffprobe missing: decode check skipped"; fi
}

# cicaalive (unmodified) against the fake libdspipc, fed by libcicaa's real ring writer.
t_cicaalive() {
    fresh_root
    "$BIN/ringfeed" "$CLIP" 9 2> feed.log &
    local fp=$!
    sleep 0.5
    "$BIN/cicaalive_host" live "$PWD/cicaalive.log" > stdout.log 2>&1 &
    local cp=$!
    sleep 8
    touch "$ROOT/shmem/aap.stop"
    wait $cp; local rc=$?
    wait $fp
    cat feed.log cicaalive.log
    [ $rc -eq 0 ] || fail "cicaalive exit $rc" || return 1
    expect_in cicaalive.log 'HEADER avcC=' || return 1
    expect_in cicaalive.log 'FIRST IDR sent' || return 1
    expect_in cicaalive.log 'CLOCK STARTED' || return 1
    expect_in cicaalive.log 'cicaalive exit rc=0' || return 1
    grep -q 'dsp_err=[1-9]' cicaalive.log && { fail "DSP errors reported"; return 1; }
    python3 "$BENCH/tools/es2annexb.py" video.es dsp_in.h264 || return 1
    if have ffprobe; then
        local n; n=$(decode_frames dsp_in.h264)
        echo "decoded frames from what the DSP received: ${n:-0}"
        [ "${n:-0}" -ge 100 ] || fail "DSP input decodes ${n:-0} frames" || return 1
    else echo "ffprobe missing: decode check skipped"; fi
}

# dspload's patch logic on a synthetic image (right size, original words at the 3 offsets).
t_dspload() {
    local img=$INST/EFS_RO/DSP/DM642/dvd_dm642.bin
    rm -rf "$INST"; mkdir -p "$(dirname "$img")"
    python3 "$BENCH/tools/make_dsp_image.py" "$img" || return 1
    "$BIN/dspload_host" patch "$PWD/out1.bin" || fail "patch rc=$?" || return 1
    python3 - "$PWD/out1.bin" <<'EOF' || { fail "patched words or size wrong"; return 1; }
import struct, sys
d = open(sys.argv[1], 'rb').read()
want = {0x094518: 0x02019029, 0x1ddcfc: 0x028019a8, 0x09ba68: 0x00000001}
got = {o: struct.unpack_from('>I', d, o)[0] for o in want}
print('patched words:', {hex(o): hex(w) for o, w in got.items()})
sys.exit(0 if got == want and len(d) == 2363004 else 1)
EOF
    python3 "$BENCH/tools/make_dsp_image.py" "$img" --patched
    "$BIN/dspload_host" patch "$PWD/out2.bin" || fail "re-patch of a patched image rc=$?" || return 1
    "$BIN/dspload_host" verify "$PWD/out1.bin" "$PWD/out2.bin" || fail "re-patch is not identical" || return 1
    echo "re-patch identical"
    python3 "$BENCH/tools/make_dsp_image.py" "$img" --corrupt
    "$BIN/dspload_host" patch "$PWD/out3.bin" > corrupt.log
    local rc=$?
    cat corrupt.log
    [ $rc -ne 0 ] || fail "unknown image was accepted" || return 1
    expect_in corrupt.log 'PATCH unknown DSP image' || return 1
}

# dspload with the optional DSP code payload (tools/dsp/shim): applied exactly when it
# fits, skipped (plain patched image) when it does not; "on" accepts the larger image.
t_dspload_shim() {
    local img=$INST/EFS_RO/DSP/DM642/dvd_dm642.bin pay=$INST/aap/dspshim.bin T=$BENCH/tools/shim_payload.py
    rm -rf "$INST"; mkdir -p "$(dirname "$img")" "$INST/aap"
    python3 "$BENCH/tools/make_dsp_image.py" "$img" || return 1
    "$BIN/dspload_host" patch "$PWD/plain.bin" > plain.log || fail "plain patch rc=$?" || return 1
    grep -q SHIM plain.log && { fail "shim message without a payload"; return 1; }
    python3 "$T" make "$img" "$pay" || return 1
    "$BIN/dspload_host" patch "$PWD/shim.bin" > shim.log || fail "patch with payload rc=$?" || return 1
    cat shim.log
    expect_in shim.log 'SHIM_OK section 0x81ebfb00 64 bytes, 12 words' || return 1
    python3 "$T" check "$PWD/plain.bin" "$PWD/shim.bin" "$pay" || fail "shimmed image != reference" || return 1
    local bad
    for bad in --bad-old --overlap --other-image; do
        python3 "$T" make "$img" "$pay" $bad || return 1
        "$BIN/dspload_host" patch "$PWD/bad.bin" > bad.log || fail "$bad: patch rc=$?" || return 1
        echo "$bad: $(grep SHIM bad.log)"
        expect_in bad.log 'SHIM_SKIPPED' "$bad payload was not skipped" || return 1
        "$BIN/dspload_host" verify "$PWD/plain.bin" "$PWD/bad.bin" || fail "$bad: image differs from plain" || return 1
    done
    # "on" checks the patched image before linking it (the link itself fails on the host)
    "$BIN/dspload_host" on "$PWD/shim.bin" > on.log 2>&1; cat on.log
    grep -q DSP_IMAGE_MISSING_OR_SIZE on.log && { fail "on refused the shimmed image"; return 1; }
    expect_in on.log 'DSP_LINK' "on did not get to the link step" || return 1
    head -c 1000000 "$PWD/shim.bin" > trunc.bin
    "$BIN/dspload_host" on "$PWD/trunc.bin" > on2.log 2>&1; cat on2.log
    expect_in on2.log 'DSP_IMAGE_MISSING_OR_SIZE' "on accepted a truncated image" || return 1
}

# CarPlay through the Carlinkit dongle backend (ccpa_core.c) against a fake dongle: start
# sequence, plug, High-profile video into the same queue as AA, USB audio ring, iDrive ->
# knob/buttons, heartbeats, unplug/replug, Disconnect. The video that comes out must decode.
t_carplay() {
    fresh_root
    echo "720 480 30 160" > "$ROOT/aap/ccpa.txt"
    : > "$ROOT/aap/ccpa_usbaudio.on"
    "$BIN/fake_dongle" "$BENCH/fixtures/carplay_720x480_high.h264" 60; local rc=$?
    rm -f "$ROOT/aap/ccpa.txt" "$ROOT/aap/ccpa_usbaudio.on"
    [ $rc -eq 0 ] || fail "fake_dongle exit $rc" || return 1
    local n prof
    n=$(decode_frames consumer_out.h264)
    prof=$(ffprobe -v error -select_streams v:0 -show_entries stream=profile -of default=nw=1:nk=1 consumer_out.h264)
    echo "decoded frames: $n, profile: $prof"
    [ "${n:-0}" -ge 60 ] || fail "only ${n:-0} frames of the CarPlay video decode" || return 1
    [ "$prof" = "High" ] || fail "profile $prof (want High, like CarPlay)" || return 1
}

# The real installer script under ksh in a fake CIC + stick; twice (second run must not reboot).
t_installer() {
    have ksh || { echo "ksh missing: test skipped"; return 0; }
    python3 "$BENCH/tools/make_dsp_image.py" "$PWD/orig.bin" || return 1
    python3 "$BENCH/tools/installer_sandbox.py" "$INST" "$BIN/dspload_host" "$PWD/orig.bin" || return 1
    ksh "$INST/copie_scr.sh"; local rc=$?
    cp "$INST/usb/AAINSTALL.TXT" run1.txt; cat run1.txt
    [ $rc -eq 0 ] || fail "first run exit $rc" || return 1
    for p in 'INSTALLED .*/libcicaa.so' 'INSTALLED .*/hu.key' 'SETTING_INSTALLED video.txt' 'PATCH_OK' \
             'INSTALLED .*/dvd_dm642_aa.bin' 'LEGACY_BACKED_UP' 'LEGACY_REMOVED' 'PLUGIN_INSTALLED' \
             'INSTALLED .*/hbuser/f30/ro/Plugins/AAP/AAPlugin.xml' 'INSTALLED_REBOOTING' '\[fake reboot\]'; do
        expect_in run1.txt "$p" || return 1
    done
    [ ! -e "$INST/EFS_RO/Hmi/data/ro/Plugins/CMD" ] || { fail "legacy plugin folder still present"; return 1; }
    [ -f "$INST/usb/AALEGACY/CicMenuDemo.so" ] || { fail "legacy plugin not backed up to the stick"; return 1; }
    ksh "$INST/copie_scr.sh"; rc=$?
    cp "$INST/usb/AAINSTALL.TXT" run2.txt; cat run2.txt
    [ $rc -eq 0 ] || fail "second run exit $rc" || return 1
    expect_in run2.txt 'UP_TO_DATE_NO_REBOOT' "second run changed something (reboot loop risk)" || return 1
    grep -q 'fake reboot' run2.txt && { fail "second run rebooted"; return 1; }
    # run 3: the stick brings a DSP code payload -> installed, applied, one reboot
    python3 "$BENCH/tools/shim_payload.py" make "$INST/EFS_RO/DSP/DM642/dvd_dm642.bin" "$INST/usb/AAP/dspshim.bin" || return 1
    ksh "$INST/copie_scr.sh" || fail "third run exit $?" || return 1
    cp "$INST/usb/AAINSTALL.TXT" run3.txt; grep -E 'dspshim|SHIM|dvd_dm642_aa|REBOOT|reboot' run3.txt
    for p in 'INSTALLED .*/dspshim.bin' 'SHIM_OK' 'INSTALLED .*/dvd_dm642_aa.bin' '\[fake reboot\]'; do
        expect_in run3.txt "$p" || return 1
    done
    # run 4: payload gone from the stick -> removed from the CIC, plain DSP image again
    rm -f "$INST/usb/AAP/dspshim.bin"
    ksh "$INST/copie_scr.sh" || fail "fourth run exit $?" || return 1
    cp "$INST/usb/AAINSTALL.TXT" run4.txt; grep -E 'dspshim|SHIM|dvd_dm642_aa|REBOOT|reboot' run4.txt
    for p in 'REMOVED .*/dspshim.bin' 'INSTALLED .*/dvd_dm642_aa.bin' '\[fake reboot\]'; do
        expect_in run4.txt "$p" || return 1
    done
    grep -q SHIM run4.txt && { fail "payload still applied after removal"; return 1; }
    return 0
}

# The read-only DSP dump stick under ksh: copies /mnt/EFS_RO/DSP, changes nothing on the CIC,
# and does nothing at all on a stick without the AADSPDUMP folder.
t_dspdump() {
    have ksh || { echo "ksh missing: test skipped"; return 0; }
    local root=$PWD/sb
    mkdir -p "$root/EFS_RO/DSP/DM642" "$root/usb" "$root/tmp" "$root/fakebin"
    python3 "$BENCH/tools/make_dsp_image.py" "$root/EFS_RO/DSP/DM642/dvd_dm642.bin" || return 1
    echo other > "$root/EFS_RO/DSP/DM642/other.bin"
    python3 - "$REPO" "$root" <<'PY' || return 1
import sys
sys.path.insert(0, sys.argv[1] + '/bench/tools')
from installer_sandbox import rewrite
src = open(sys.argv[1] + '/installer/dspdump_scr.plain.sh').read()
open(sys.argv[2] + '/copie_scr.sh', 'w').write(rewrite(src, sys.argv[2]))
PY
    local before; before=$(cd "$root/EFS_RO" && ls -lR . | shasum)
    ksh "$root/copie_scr.sh" || fail "run without AADSPDUMP: exit $?" || return 1
    [ -z "$(ls "$root/usb")" ] || fail "wrote to a stick without AADSPDUMP" || return 1
    mkdir "$root/usb/AADSPDUMP"
    ksh "$root/copie_scr.sh"; local rc=$?
    cp "$root/usb/AADSPDUMP.TXT" run.txt; cat run.txt
    [ $rc -eq 0 ] || fail "exit $rc" || return 1
    expect_in run.txt 'COPIED .* -> AADSPDUMP/DSP' || return 1
    expect_in run.txt 'DSP_IMAGE_SIZE 2363004: SUPPORTED' "size verdict missing" || return 1
    expect_in run.txt '^DONE$' || return 1
    cmp "$root/EFS_RO/DSP/DM642/dvd_dm642.bin" "$root/usb/AADSPDUMP/DSP/DM642/dvd_dm642.bin" \
        || fail "copied image differs" || return 1
    [ -f "$root/usb/AADSPDUMP/DSP/DM642/other.bin" ] || fail "other DSP files not copied" || return 1
    [ "$(cd "$root/EFS_RO" && ls -lR . | shasum)" = "$before" ] || fail "the CIC side changed" || return 1
    ksh "$root/copie_scr.sh" || fail "second run: exit $?" || return 1
    expect_in "$root/usb/AADSPDUMP.TXT" '^DONE$' "second run did not finish" || return 1
    grep -q QNXSH "$root/usb/AADSPDUMP.TXT" && { fail "smoke test ran without a dspload on the stick"; return 1; }
    # with a dspload on the stick (here the host build) the read-only smoke test runs
    cp "$BIN/dspload_host" "$root/usb/AADSPDUMP/dspload"
    ksh "$root/copie_scr.sh" || fail "smoke-test run: exit $?" || return 1
    grep QNXSH "$root/usb/AADSPDUMP.TXT"
    for p in 'QNXSH_VERIFY rc=0' 'QNXSH_DIFFER rc=1' 'QNXSH_LINKED rc=1' 'QNXSH_USAGE rc=1' '^DONE$'; do
        expect_in "$root/usb/AADSPDUMP.TXT" "$p" || return 1
    done
    [ -z "$(ls "$root/tmp")" ] || fail "smoke test left files in /tmp" || return 1
    [ "$(cd "$root/EFS_RO" && ls -lR . | shasum)" = "$before" ] || fail "the CIC side changed" || return 1
}

# tools/build_shimstick.py on a synthetic release zip: our dspload and payload in AAP/, our
# installer (= the base one plus the payload step), and payloads for other images refused.
t_shimstick() {
    python3 "$BENCH/tools/fake_release_zip.py" base.zip || return 1
    local img=$PWD/img.bin
    python3 "$BENCH/tools/make_dsp_image.py" "$img" || return 1
    python3 "$BENCH/tools/shim_payload.py" make "$img" pay.bin || return 1
    echo "our dspload" > dspload
    python3 "$REPO/tools/build_shimstick.py" --base base.zip --dspload dspload --payload pay.bin --out "$PWD/stick" || return 1
    cmp dspload stick/AAP/dspload && cmp pay.bin stick/AAP/dspshim.bin || fail "AAP files not replaced" || return 1
    [ "$(cat stick/AAP/cicaalive)" = "base cicaalive" ] || fail "base files not kept" || return 1
    python3 "$REPO/tools/encdec_sh.py" stick/copie_scr.sh inst.sh || return 1
    sed 's/@VERSION@/1.1.2/g' "$REPO/installer/copie_scr.plain.sh" | cmp - inst.sh || fail "installer is not ours" || return 1
    python3 "$BENCH/tools/shim_payload.py" make "$img" bad.bin --other-image || return 1
    python3 "$REPO/tools/build_shimstick.py" --base base.zip --dspload dspload --payload bad.bin --out "$PWD/stick2" > bad.log 2>&1
    cat bad.log
    expect_in bad.log 'dspload only patches' "payload for another image accepted" || return 1
}

t_plugin_state() { "$BIN/test_plugin_state"; }

# tools/dsp/dm642img.py (boot table parser, ELF writer, H.264 table scan, mvk/mvkh xrefs)
t_dsptools() { python3 "$REPO/tools/dsp/dm642img.py" selftest; }

# dspload built for the car with the open-source QNX SH toolchain (tools/qnxsh): structure
# checks (SH4, ldqnx.so.2, libc.so.2 only, known imports, page-aligned segments).
t_qnxsh() {
    [ -x "${QNXSH_TOOLS:-$HOME/tools/shnto/bin}/sh4le-elf-gcc" ] || { echo "qnxsh toolchain missing: test skipped"; return 0; }
    python3 "$REPO/tools/qnxsh/build.py" --out "$PWD/qnxsh"
}

# tools/dsp/shim/passthru.S run in a C64x simulator against fake firmware functions.
# Needs GNU binutils for tic6x (TIC6X_BIN, default ~/tools/tic6x/bin).
t_dspshim() {
    local bin=${TIC6X_BIN:-$HOME/tools/tic6x/bin}
    [ -x "$bin/tic6x-elf-as" ] || { echo "tic6x binutils missing ($bin): test skipped"; return 0; }
    python3 "$BENCH/tests/test_dspshim.py" "$bin"
}

# copie_scr.sh encoding: the transform is its own inverse and changes the bytes.
t_encdec() {
    python3 - "$REPO" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1] + '/tools')
from encdec_sh import transform
src = open(sys.argv[1] + '/installer/copie_scr.plain.sh', 'rb').read()
enc = transform(src)
ok = enc != src and transform(enc) == src
print('round trip', 'ok' if ok else 'FAILED', len(src), 'bytes')
sys.exit(0 if ok else 1)
EOF
}

# ---------------------------------------------------------------- main
build || exit 2
pass=0; failed=()
for t in "${TESTS[@]}"; do
    if ! declare -F "t_$t" >/dev/null; then echo "unknown test: $t (see --list)"; failed+=("$t"); continue; fi
    w=$OUT/work/$t; rm -rf "$w"; mkdir -p "$w"
    start=$(date +%s)
    ( cd "$w" && "t_$t" ) > "$OUT/logs/$t.log" 2>&1
    rc=$?
    secs=$(( $(date +%s) - start ))
    if [ $rc -eq 0 ]; then printf 'PASS  %-14s %3ss\n' "$t" "$secs"; pass=$((pass + 1))
    else
        printf 'FAIL  %-14s %3ss  (log: %s)\n' "$t" "$secs" "$OUT/logs/$t.log"
        grep -m3 'CHECK FAILED\|FAIL ' "$OUT/logs/$t.log" | sed 's/^/      /'
        failed+=("$t")
    fi
done
echo "${pass} passed, ${#failed[@]} failed"
[ ${#failed[@]} -eq 0 ]
