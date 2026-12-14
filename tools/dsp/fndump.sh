#!/usr/bin/env bash
# Dump functions (callers, callees, decompiled C) from a project made by analyze.sh.
#   tools/dsp/fndump.sh OUT_DIR REPORT ADDR [ADDR...]      e.g. out/dsp fns.txt 0x8197ca2c
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dir=$(cd "$1" && pwd); rep=$2; shift 2
GHIDRA_HOME=${GHIDRA_HOME:-$HOME/tools/ghidra_12.2_PUBLIC}
export JAVA_HOME=${JAVA_HOME:-$HOME/tools/jdk25/Contents/Home}
case "$rep" in /*) ;; *) rep=$PWD/$rep;; esac
"$GHIDRA_HOME/support/analyzeHeadless" "$dir/ghidra" dm642 -process dm642.elf -noanalysis \
    -scriptPath "$here/ghidra" -postScript FnDump.java "$rep" "$@" > "$dir/fndump.log" 2>&1 \
    || { tail -20 "$dir/fndump.log"; exit 1; }
grep -q "FnDump written" "$dir/fndump.log" || { grep -E "ERROR|Exception" "$dir/fndump.log" | head; exit 1; }
echo "$rep"
