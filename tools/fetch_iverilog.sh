#!/bin/sh
# Fetch a REAL Icarus Verilog (iverilog + vvp) into a prefix directory, no root needed.
#
#     tools/fetch_iverilog.sh [PREFIX]
#
# Default PREFIX: $XDG_CACHE_HOME/pijl-iverilog (falls back to ~/.cache/pijl-iverilog).
#
# What it does: downloads the distro's iverilog .deb with `apt-get download` (no root,
# no dpkg database, no lists required), extracts it with `dpkg-deb -x`, then compiles
# and runs a tiny *structural* module (two assign-based gates) to prove the result is a
# working simulator. Idempotent: if PREFIX already verifies, nothing is downloaded.
#
# It is the genuine Icarus Verilog. Nothing here is a stub, shim or replacement; if the
# download or the verification fails the script exits non-zero and says so.
#
# Output on success (last two lines, machine-readable):
#
#     PIJL_IVERILOG_BIN=<PREFIX>/usr/bin
#     PIJL_IVERILOG_IVL=<PREFIX>/usr/lib/x86_64-linux-gnu/ivl
#
# Env convention (this is what tests and other tools key off of):
#
#   PIJL_IVERILOG_BIN  a directory containing BOTH `iverilog` and `vvp`
#   PIJL_IVERILOG_IVL  optional; the -B driver directory. MANDATORY when using an
#                      extracted tree -- without it iverilog looks in
#                      <PREFIX>/usr/x86_64-linux-gnu/ivl (no "lib/") and fails.
#
# so a compile+run is:
#
#   "$PIJL_IVERILOG_BIN/iverilog" -B "$PIJL_IVERILOG_IVL" -g2012 -o sim.vvp tb.sv dut.sv
#   "$PIJL_IVERILOG_BIN/vvp" sim.vvp
#
# When iverilog comes from PATH instead (CI: `apt-get install -y iverilog`), no -B is
# needed and PIJL_IVERILOG_IVL should be unset.
set -eu

PREFIX=${1:-${PIJL_IVERILOG_BIN_PREFIX:-}}
if [ -z "$PREFIX" ]; then
    cache=${XDG_CACHE_HOME:-$HOME/.cache}
    PREFIX=$cache/pijl-iverilog
fi
IVL=$PREFIX/usr/lib/x86_64-linux-gnu/ivl
BIN=$PREFIX/usr/bin

die() {
    echo "fetch_iverilog: FAILED: $*" >&2
    exit 1
}

verify() {
    # Compile + run a structural AND made of a NAND and a NOT (assigns only). Prints the
    # truth table; we require exactly the expected four lines.
    [ -x "$BIN/iverilog" ] && [ -x "$BIN/vvp" ] && [ -d "$IVL" ] || return 1
    work=$PREFIX/.verify
    rm -rf "$work"
    mkdir -p "$work"
    cat >"$work/and2.sv" <<'EOF'
module and2(input a, input b, output y);
  wire n;
  assign n = ~(a & b);   // NAND
  assign y = ~n;         // NOT  => AND, structurally, zero delay
endmodule
module tb;
  reg a, b;
  wire y;
  and2 u(.a(a), .b(b), .y(y));
  initial begin
    a = 0; b = 0; #1 $display("%0d%0d%0d", a, b, y);
    a = 0; b = 1; #1 $display("%0d%0d%0d", a, b, y);
    a = 1; b = 0; #1 $display("%0d%0d%0d", a, b, y);
    a = 1; b = 1; #1 $display("%0d%0d%0d", a, b, y);
    $finish;
  end
endmodule
EOF
    "$BIN/iverilog" -B "$IVL" -g2012 -o "$work/and2.vvp" "$work/and2.sv" \
        >"$work/compile.log" 2>&1 || {
        echo "fetch_iverilog: iverilog failed to compile the verify snippet:" >&2
        cat "$work/compile.log" >&2
        return 1
    }
    got=$("$BIN/vvp" "$work/and2.vvp" 2>&1 | grep -E '^[01]{3}$' || true)
    want='000
010
100
111'
    [ "$got" = "$want" ] || {
        echo "fetch_iverilog: verification trace mismatch; got:" >&2
        echo "$got" >&2
        return 1
    }
    rm -rf "$work"
    return 0
}

if verify; then
    echo "fetch_iverilog: $PREFIX already good (its iverilog ran a structural AND)."
else
    command -v apt-get >/dev/null 2>&1 || die "no apt-get; fetch the .deb by hand (see header)"
    command -v dpkg-deb >/dev/null 2>&1 || die "no dpkg-deb; cannot extract the .deb"
    mkdir -p "$PREFIX/deb"
    if [ -n "$(ls "$PREFIX"/deb/iverilog_*.deb 2>/dev/null || true)" ]; then
        echo "fetch_iverilog: reusing cached .deb in $PREFIX/deb"
    else
        echo "fetch_iverilog: apt-get download iverilog -> $PREFIX/deb"
        (cd "$PREFIX/deb" && apt-get download iverilog) ||
            die "apt-get download iverilog failed (network? mirror?)"
    fi
    deb=$(ls "$PREFIX"/deb/iverilog_*.deb | head -1)
    echo "fetch_iverilog: dpkg-deb -x $deb $PREFIX"
    dpkg-deb -x "$deb" "$PREFIX" || die "dpkg-deb -x failed"
    chmod -R a+rX "$PREFIX" 2>/dev/null || true
    verify || die "extracted $deb but it does not compile+run a structural module"
    echo "fetch_iverilog: installed and verified $PREFIX"
fi

"$BIN/iverilog" -B "$IVL" -V 2>&1 | head -1
echo "PIJL_IVERILOG_BIN=$BIN"
echo "PIJL_IVERILOG_IVL=$IVL"
