import json,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path('oracle').resolve()));import sta_ngspice as s
ROOT=Path('/opt/pdks');OUT=Path('oracle/.scratch-oq017-003e/geometry');OUT.mkdir(exist_ok=True)
DUT='''.subckt audit_geom I ZN VDD VNW VPW VSS
X0 ZN I VSS VPW nfet_05v0 ad=0.2112p pd=1.84u as=0.2112p ps=1.84u w=0.48u l=0.6u
X1 ZN I VDD VNW pfet_05v0 ad=0.5368p pd=3.32u as=0.5368p ps=3.32u w=1.22u l=0.5u
.ends audit_geom
XDUT i zn vdd vnw vpw vss audit_geom'''
res={}
for tr in ('rise','fall'):
 w=OUT/tr;w.mkdir(exist_ok=True);wave=(w/'wave.dat').resolve();deck=s.make_deck(ROOT,'clkinv',tr,wave).replace(s.SPECS['clkinv']['dut'],DUT)
 p=w/'deck.cir';p.write_text(deck);r=subprocess.run(['ngspice','-b',str(p.resolve())],cwd=s.variant_root(ROOT,'gf180mcu')/'libs.tech/ngspice',stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=360)
 (w/'stdout.txt').write_text(r.stdout)
 try:m=s.measure(s.read_waveform(wave),'clkinv',tr);m['returncode']=r.returncode
 except Exception as e:m={'error':repr(e),'returncode':r.returncode}
 res[tr]=m;print(tr,'delay_ps',m.get('delay_s',0)*1e12,'slew_ps',m.get('output_slew_s',0)*1e12,'rc',r.returncode)
(OUT/'results.json').write_text(json.dumps(res,indent=2,sort_keys=True)+'\n')
