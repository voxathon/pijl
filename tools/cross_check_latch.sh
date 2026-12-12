#!/bin/sh
# Cross-check one pijl macro against a hand-written structural SystemVerilog twin, run
# for real in Icarus Verilog, and diff the traces line by line.
#
#   tools/cross_check_latch.sh [PREFIX]      # PREFIX: iverilog install (default
#                                            # $XDG_CACHE_HOME/pijl-iverilog)
#
# This is the acceptance comparison in miniature, done by hand before the exporter and
# the differential test existed: the fixture is tests/test_engine.py's `sr_latch`
# (active-low NAND SR latch: IN s, r -> OUT q, nq), the SV is its literal structural
# translation (two NAND assigns), and the vector list is driven through
# `pijl run --ticks 8 --noise 0` and through vvp, then compared with diff.
#
# TICK CONTRACT this demonstrates (see docs/ysv-export.md by the exporter, and #sv):
#   * exported SV has zero-delay assigns, so iverilog settles in delta cycles at time t;
#     pijl needs one tick per gate in the longest chain from a changed input to a pin.
#   * therefore the testbench holds each vector for N >= (longest chain) delay units,
#     N = 8 here, then samples. `--ticks 8` on the pijl side is the same budget.
#   * `--noise 0` on the pijl side (no power-on randomisation) matches iverilog's X at
#     time 0, and the first vectors drive the latch to a known state.
set -eu

PREFIX=${1:-${XDG_CACHE_HOME:-$HOME/.cache}/pijl-iverilog}
IVLBIN=$PREFIX/usr/bin
IVL=$PREFIX/usr/lib/x86_64-linux-gnu/ivl
work=${XDG_CACHE_HOME:-$HOME/.cache}/cross-check-latch

[ -x "$IVLBIN/iverilog" ] && [ -d "$IVL" ] || {
    echo "cross_check_latch: no iverilog at $PREFIX; run tools/fetch_iverilog.sh first" >&2
    exit 1
}
root=$(cd "$(dirname "$0")/.." && pwd)

# How to run python with pijl importable. $UV run works in a normal checkout (the
# documented way), but it needs a writable uv cache/venv, which a bare sandbox may not
# have -- so $PIJL_PYTHON (or plain python3) is tried first.
py=${PIJL_PYTHON:-}
if [ -z "$py" ]; then
    for c in "$XDG_CACHE_HOME/pijl-venv/bin/python3" python3; do
        if "$c" -c "import numpy" >/dev/null 2>&1; then py=$c; break; fi
    done
fi
[ -n "$py" ] || py="python3"
rm -rf "$work"
mkdir -p "$work"
cd "$root"

# the fixture project: reuse the test helper so pijl and the SV describe the same thing
PYTHONPATH="$root/src:$root/tests" PIJL_DATA="$work/data" "$py" - >/dev/null <<'EOF'
from test_engine import sr_latch

from pijl.project import Project
from pijl.storage import MacroStore

store = MacroStore(Project.open("bench").macros_dir)
store.save("latch", sr_latch())
EOF

cat >"$work/latch.sv" <<'EOF'
// structural twin of tests/test_engine.py sr_latch (IN s, r -> OUT q, nq)
module sr_latch(input s, input r, output q, output nq);
  wire n3, n4;
  assign n3 = ~(s & n4);
  assign n4 = ~(r & n3);
  assign q  = n3;
  assign nq = n4;
endmodule

module tb;
  reg s, r;
  wire q, nq;
  sr_latch u(.s(s), .r(r), .q(q), .nq(nq));
  task vec(input a, input b);   // one vector, held for 8 pijl ticks
    begin
      s = a; r = b; #8;
      $display("q=%0b nq=%0b", q, nq);
    end
  endtask
  initial begin
    vec(0,1); vec(1,1); vec(1,0); vec(1,1); vec(0,1); vec(1,1);
    $finish;
  end
endmodule
EOF

"$IVLBIN/iverilog" -B "$IVL" -g2012 -o "$work/latch.vvp" "$work/latch.sv"
"$IVLBIN/vvp" "$work/latch.vvp" | grep -E '^q=' >"$work/sv.txt"

printf 's=0 r=1\ns=1 r=1\ns=1 r=0\ns=1 r=1\ns=0 r=1\ns=1 r=1\n' |
    PYTHONPATH="$root/src" PIJL_DATA="$work/data" \
    "$py" -c 'import sys; from pijl.cli import main; sys.exit(main())' run latch - \
        -p bench --ticks 8 --noise 0 >"$work/pijl.txt" 2>"$work/pijl.err"

echo "--- pijl run latch --ticks 8 --noise 0 ---"
cat "$work/pijl.txt"
echo "--- iverilog (vvp) on the structural twin ---"
cat "$work/sv.txt"
if diff -u "$work/pijl.txt" "$work/sv.txt"; then
    echo "cross_check_latch: traces IDENTICAL ($(wc -l <"$work/sv.txt") vectors)"
else
    echo "cross_check_latch: TRACES DIVERGE (see diff above)" >&2
    exit 1
fi
