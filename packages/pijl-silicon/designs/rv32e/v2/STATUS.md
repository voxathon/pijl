# RV32E v2 preparation — RED / NOT REVIEW READY

`benchmark_authorized: false`. No physical flow, score, benchmark, RTL or
transistor run, or PROCTOR SIGN-OFF is claimed. v1 and all older designs remain
byte-identical. v2 is a new candidate after v1's recorded self-check RED.

Independent source-reference self-check: 1 test, **0 PASS / 1 FAIL**; 88 events,
EBREAK at PC 444, x1=17 (JALR injected-failure path executed), data signature
0xbad00011. Expected pass is x1=0 and signature 0xc0de0001.

Generic-vs-reference differential: **0 PASS / 0 run**. Directed ISA tests and
negative controls: **0 PASS / 0 run**. Generation initially exposed an
`UnboundLocalError` in the load/store address selection, corrected immediately
before this status was written; a complete generation check is still required.

Source files compile with `py_compile`. Review must not proceed on a PASS claim;
fix the JALR target test, regenerate v2 deterministically, then implement/run
differential, directed and negative controls. Shared CONST omission workaround
is local to this candidate and needs independent review.
