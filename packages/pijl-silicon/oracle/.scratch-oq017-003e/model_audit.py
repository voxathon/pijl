import json, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path('oracle').resolve()))
import sta_ngspice as s
ROOT=Path('/opt/pdks')
OUT=Path('oracle/.scratch-oq017-003e')
CELL=s.SPECS['clkinv']['cell']
variants={
 'shipped': 'XDUT i zn vdd vnw vpw vss '+CELL,
 'plain_05v0': '''.subckt audit_plain I ZN VDD VNW VPW VSS
X_i_0 ZN I VSS VPW nfet_05v0 W=4.8e-07 L=6e-07
X_i_1 ZN I VDD VNW pfet_05v0 W=1.22e-06 L=5e-07
.ends audit_plain
XDUT i zn vdd vnw vpw vss audit_plain''',
 'plain_06v0': '''.subckt audit_plain I ZN VDD VNW VPW VSS
X_i_0 ZN I VSS VPW nfet_06v0 W=4.8e-07 L=6e-07
X_i_1 ZN I VDD VNW pfet_06v0 W=1.22e-06 L=5e-07
.ends audit_plain
XDUT i zn vdd vnw vpw vss audit_plain''',
 'dss_06v0': '''.subckt audit_dss I ZN VDD VNW VPW VSS
X_i_0 ZN I VSS VPW nfet_06v0_dss W=4.8e-07 L=6e-07
X_i_1 ZN I VDD VNW pfet_06v0_dss W=1.22e-06 L=5e-07
.ends audit_dss
XDUT i zn vdd vnw vpw vss audit_dss''',
 'dss_zero_sab': '''.subckt audit_dss0 I ZN VDD VNW VPW VSS
X_i_0 ZN I VSS VPW nfet_06v0_dss W=4.8e-07 L=6e-07 s_sab=0 d_sab=0
X_i_1 ZN I VDD VNW pfet_06v0_dss W=1.22e-06 L=5e-07 s_sab=0 d_sab=0
.ends audit_dss0
XDUT i zn vdd vnw vpw vss audit_dss0''',
 'dss_n_only': '''.subckt audit_dssn I ZN VDD VNW VPW VSS
X_i_0 ZN I VSS VPW nfet_06v0_dss W=4.8e-07 L=6e-07
X_i_1 ZN I VDD VNW pfet_05v0 W=1.22e-06 L=5e-07
.ends audit_dssn
XDUT i zn vdd vnw vpw vss audit_dssn''',
 'dss_p_only': '''.subckt audit_dssp I ZN VDD VNW VPW VSS
X_i_0 ZN I VSS VPW nfet_05v0 W=4.8e-07 L=6e-07
X_i_1 ZN I VDD VNW pfet_06v0_dss W=1.22e-06 L=5e-07
.ends audit_dssp
XDUT i zn vdd vnw vpw vss audit_dssp''',
}
results={}
for name,dut in variants.items():
  results[name]={}
  for transition in ('rise','fall'):
    work=OUT/name; work.mkdir(parents=True,exist_ok=True)
    wave=(work/(transition+'.dat')).resolve()
    deck=s.make_deck(ROOT,'clkinv',transition,wave)
    deck=deck.replace(s.SPECS['clkinv']['dut'],dut)
    path=work/(transition+'.cir'); path.write_text(deck)
    run=subprocess.run(['ngspice','-b',str(path.resolve())],cwd=s.variant_root(ROOT,'gf180mcu')/'libs.tech/ngspice',text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=360)
    (work/(transition+'.stdout.txt')).write_text(run.stdout)
    try:
      rows=s.read_waveform(wave); m=s.measure(rows,'clkinv',transition); m['returncode']=run.returncode; m['samples']=len(rows)
    except Exception as e: m={'error':repr(e),'returncode':run.returncode}
    results[name][transition]=m
    print(name,transition,json.dumps(m),flush=True)
(OUT/'model_results.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
