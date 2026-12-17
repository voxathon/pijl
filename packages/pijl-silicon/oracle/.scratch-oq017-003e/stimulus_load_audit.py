import json, subprocess, sys
from pathlib import Path
sys.path.insert(0,str(Path('oracle').resolve()))
import sta_ngspice as s
ROOT=Path('/opt/pdks'); OUT=Path('oracle/.scratch-oq017-003e/stimulus_load'); OUT.mkdir(exist_ok=True)
cases=[('official',None,None),('temp25',25,None),('cap1f',None,1e-15),('cap10f',None,10e-15),('cap52p4f',None,52.4e-15),('dss_temp25',25,None),('dss_cap1f',None,1e-15)]
results={}
for name,temp,cap in cases:
 results[name]={}
 for tr in ('rise','fall'):
  work=OUT/(name+'-'+tr);work.mkdir(exist_ok=True)
  wave=(work/'waveform.dat').resolve();deck=s.make_deck(ROOT,'clkinv',tr,wave)
  if temp is not None:deck=deck.replace('VDD vdd 0 1.8',f'.temp {temp}\nVDD vdd 0 1.8',1)
  if cap is not None:deck=deck.replace(f'CLOAD zn 0 {s.SPECS["clkinv"]["load_f"]:.17g}',f'CLOAD zn 0 {cap:.17g}',1)
  if name.startswith('dss'):
   deck=deck.replace(s.SPECS['clkinv']['dut'],'.subckt audit_dss I ZN VDD VNW VPW VSS\nX_i_0 ZN I VSS VPW nfet_06v0_dss W=4.8e-07 L=6e-07\nX_i_1 ZN I VDD VNW pfet_06v0_dss W=1.22e-06 L=5e-07\n.ends audit_dss\nXDUT i zn vdd vnw vpw vss audit_dss')
  path=work/'deck.cir';path.write_text(deck)
  run=subprocess.run(['ngspice','-b',str(path.resolve())],cwd=s.variant_root(ROOT,'gf180mcu')/'libs.tech/ngspice',text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=360)
  (work/'stdout.txt').write_text(run.stdout)
  try:
   m=s.measure(s.read_waveform(wave),'clkinv',tr);m['returncode']=run.returncode
  except Exception as e:m={'error':repr(e),'returncode':run.returncode}
  results[name][tr]=m
  print(name,tr,'delay_ps',m.get('delay_s',0)*1e12,'derated_slew_ps',m.get('output_slew_s',0)*1e12,'rc',run.returncode,flush=True)
(OUT/'results.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
