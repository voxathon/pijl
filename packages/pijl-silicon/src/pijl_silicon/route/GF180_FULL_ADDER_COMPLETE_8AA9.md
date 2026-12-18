<3116 chars written to packages/pijl-silicon/src/pijl_silicon/route/GF180_FULL_ADDER_COMPLETE_8AA9.md; use read_file if you need it again>
## Final complete-route controls

The complete placement was routed twice with the same input.  Both JSON
representations and metrics compared equal: **8 routed, 0 unrouted, 24 vias,
327430 DBU**, in 277.75 s total.  Routing the complete DEF also exposed a
separate route-owned GDS defect: reflected SREFs used signed `i2(0x8000)`.
The correction writes the GDS bitfield as two unsigned bytes; a focused test
checks `FN -> 0x8000` and `N -> no STRANS`.  The resulting real GDS has SHA256
`cc28a6ba548b8743a0024d54e2d75515f2e798e8522f231e704e9e514b88e795`.
This GDS correction is not an oracle/DRC/LVS result.
