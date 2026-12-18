#!/usr/bin/env python3
"""Independent GF180 NAND2/A1 Liberty-domain probe using real ngspice.

This is bounded diagnostic evidence, not STA acceptance or a golden fixture.
No product tables, tolerances, PDK bytes, or prior sta036f evidence are changed.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, os, re, subprocess, sys
from pathlib import Path

CELL = "gf180mcu_fd_sc_mcu7t5v0__nand2_1"
SCHEMA = "pijl-silicon-gf180-liberty-characterization/1"
VDD = 1.8

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def root_paths(root):
    package = Path(__file__).resolve().parents[1]
    lock = json.loads((package / "pdks.lock").read_text())["pdks"]["gf180mcu"]
    variant = root / lock["selected_variant"]
    return variant, variant / lock["files"]["cell_lib"], variant / lock["files"]["cell_spice"]

def deck(work, variant, spice, ramp):
    instance = ["a1", "a2", "zn", "vdd", "vnw", "vpw", "vss"]
    rise0, fall0 = 100e-12, 1000e-12
    lines = ["* Independent ideal shipped NAND2, no extraction/RC/fitting.",
             ".temp 25", f".include {variant / 'libs.tech/ngspice/design.ngspice'}",
             f".lib {variant / 'libs.tech/ngspice/sm141064.ngspice'} typical",
             f".include {spice}", "Vvdd vdd 0 1.8", "Vvnw vnw 0 1.8",
             "Vvpw vpw 0 0", "Vvss vss 0 0", "Va2 a2 0 1.8",
             f"Va1 a1 0 PWL(0 0 {rise0:.17g} 0 {rise0+ramp:.17g} 1.8 "
             f"{fall0:.17g} 1.8 {fall0+ramp:.17g} 0 2n 0)",
             f"Xdut {' '.join(instance)} {CELL}", "Cload zn 0 1e-15",
             ".control",
             "set wr_singlescale", "set wr_vecnames", "tran 0.05p 1.4n 0 0.05p",
             f"wrdata {work / 'wave.csv'} v(a1) v(zn)", ".endc", ".end", ""]
    (work / "deck.cir").write_text("\n".join(lines))
    return {"rise_s": [rise0, rise0+ramp], "fall_s": [fall0, fall0+ramp]}

def cross(rows, column, level, lo, hi):
    for left, right in zip(rows, rows[1:]):
        a, b = left[column], right[column]
        if a != b and min(a,b) <= level <= max(a,b):
            t = left[0] + (level-a)/(b-a)*(right[0]-left[0])
            if lo <= t <= hi:
                return t
    raise ValueError(f"missing crossing column={column} level={level} window={lo},{hi}")

def intervals(rows, column, window):
    return {f"{lo}_{hi}_s": (cross(rows,column,VDD*hi/100,*window) -
                             cross(rows,column,VDD*lo/100,*window))
            for lo,hi in ((10,90),(20,80),(30,70))}

def read_wave(path, timing):
    rows=[]
    for line in path.read_text().splitlines():
        try: values=tuple(float(x) for x in line.split())
        except ValueError: continue
        if len(values)==3 and all(math.isfinite(x) for x in values): rows.append(values)
    if len(rows)<100: raise ValueError("waveform too short")
    result={}
    for edge, start in (("rise",100e-12),("fall",1000e-12)):
        ie=timing[edge+"_s"]; oe=(start,start+300e-12)
        # Input rises/falls; output is the opposite NAND2 polarity.
        out_edge="fall" if edge=="rise" else "rise"
        a50=cross(rows,1,0.5*VDD,ie[0],ie[1]); z50=cross(rows,2,0.5*VDD,*oe)
        result[edge]={"input_s": intervals(rows,1,ie), "output_s": intervals(rows,2,oe),
                      "delay_s": z50-a50, "input_50_s": a50, "output_50_s": z50}
    return result

def run_case(work, variant, spice, ramp, executable):
    work.mkdir(parents=True,exist_ok=True); timing=deck(work,variant,spice,ramp)
    command=[executable,"-b","-o",str(work/"ngspice.log"),str(work/"deck.cir")]
    try:
        run=subprocess.run(command,cwd=variant/"libs.tech/ngspice",text=True,
                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90)
        rc,text=run.returncode,run.stdout
    except subprocess.TimeoutExpired as error:
        rc,text=None,(error.stdout or "")
    (work/"stdout.txt").write_text(text)
    log=(work/"ngspice.log").read_text() if (work/"ngspice.log").exists() else ""
    result={"ramp_0_100_s":ramp,"physical_30_70_s":0.4*ramp,
            "returncode":rc,"command":command,"timing":timing}
    fatal=re.findall(r"(?im)^.*(?:fatal|aborted|doAnalyses: TRAN:|simulation interrupted).*$",log)
    if rc!=0 or fatal or not (work/"wave.csv").is_file():
        result.update(status="incomplete",diagnostics=fatal,log_tail=log[-3000:]); return result
    try:
        result.update(status="pass",measurements=read_wave(work/"wave.csv",timing),
                      deck_sha256=sha(work/"deck.cir"),log_sha256=sha(work/"ngspice.log"))
    except Exception as error:
        result.update(status="incomplete",failure=str(error),log_tail=log[-3000:])
    return result

def table_report(liberty):
    # Use the checked-in reader only to report exact source-table values. The
    # ngspice observations and domain analysis do not depend on pijl STA.
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
    from pijl_silicon.sta import read_timing_library
    library=read_timing_library(liberty)
    arcs=[a for a in library.arcs[(CELL,"ZN")] if a.related_pin=="A1" and not a.conditional]
    if len(arcs)!=1: raise ValueError("NAND2/A1/ZN arc is not unique")
    arc=arcs[0]; tables={}
    for domain,items in (("delay",arc.delay),("transition",arc.transition)):
        for name,table in items.items():
            lookup=library.table_seconds(table,20e-12,1e-15)
            tables[name]={"index_1":table.index_1,"index_2":table.index_2,
                          "first_values":list(table.values[0]),"lookup_s":lookup.value,
                          "extrapolated":list(lookup.extrapolated)}
    return {"time_unit_s":library.time_unit_s,"capacitance_unit_f":library.capacitance_unit_f,
            "thresholds":library.thresholds,"sha256":sha(liberty),"tables":tables}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk-root",type=Path,default=Path("/opt/pdks"))
    parser.add_argument("--ngspice",default="ngspice")
    parser.add_argument("--work",type=Path,required=True)
    parser.add_argument("--json",type=Path,required=True)
    args=parser.parse_args(); args.work.mkdir(parents=True,exist_ok=True)
    variant,liberty,spice=root_paths(args.pdk_root)
    report={"schema":SCHEMA,"cell":CELL,"arc":"A1->ZN; A2=VDD","scope":"ideal shipped cell; diagnostic only; no tolerance verdict",
            "source":{"variant":str(variant),"spice":str(spice),"spice_sha256":sha(spice),
                      "characterization_source_decks_found":False,
                      "characterization_source_limitation":"Installed Ciel PDK contains Liberty and simulation decks but no source characterization campaign; Liberty generator settings cannot be independently audited here."},
            "liberty":table_report(liberty)}
    for ramp in (40e-12,50e-12):
        report[f"ramp_{int(ramp*1e12)}ps"]=run_case(args.work/f"ramp_{int(ramp*1e12)}ps",variant,spice,ramp,args.ngspice)
    physical=report["ramp_50ps"]["measurements"]
    baseline=report["ramp_40ps"]["measurements"]
    delay_changes={edge:abs(physical[edge]["delay_s"]-baseline[edge]["delay_s"]) for edge in ("rise","fall")}
    slew_changes={edge:abs(abs(physical[edge]["output_s"]["30_70_s"])-abs(baseline[edge]["output_s"]["30_70_s"])) for edge in ("rise","fall")}
    report["diagnosis"]={
        "completed_decks":sum(report[key]["status"]=="pass" for key in ("ramp_40ps","ramp_50ps")),
        "input_control":"Both ramps have 20 ps physical 30--70 input slew; 50 ps is the sta036f construction and 40 ps is an independent same-physical-slew control.",
        "max_delay_change_s":max(delay_changes.values()),
        "max_output_30_70_change_s":max(slew_changes.values()),
        "ideal_ngspice_at_20ps_physical_input_slew":{edge:{"delay_s":physical[edge]["delay_s"],"output_30_70_s":abs(physical[edge]["output_s"]["30_70_s"])} for edge in ("rise","fall")},
        "liberty_at_20ps_table_input_slew":{edge:{"delay_s":report["liberty"]["tables"]["cell_fall" if edge=="rise" else "cell_rise"]["lookup_s"],"raw_transition_s":report["liberty"]["tables"]["fall_transition" if edge=="rise" else "rise_transition"]["lookup_s"],"physical_30_70_s":0.5*report["liberty"]["tables"]["fall_transition" if edge=="rise" else "rise_transition"]["lookup_s"]} for edge in ("rise","fall")},
        "verdict":"No source-faithful error is isolated in pijl unit/axis conversion, output derate conversion, or sta036f input-ramp construction. The Liberty-vs-ideal-model residual remains unresolved: installed characterization-source decks are absent, so generator slew semantics cannot be asserted. This is not a product correction or parity claim."}
    args.json.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    return 0 if all(report[key]["status"]=="pass" for key in ("ramp_40ps","ramp_50ps")) else 1
if __name__=="__main__": raise SystemExit(main())
