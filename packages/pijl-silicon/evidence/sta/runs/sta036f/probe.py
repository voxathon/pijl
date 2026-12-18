from __future__ import annotations
import hashlib, importlib, json, math, os, re, shutil, subprocess, sys, traceback
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.place.defout import text
from pijl_silicon.route import route_file
from pijl_silicon.extract import extract_file
from pijl_silicon.extract.rc import extract_routed_rc
from pijl_silicon.sta import align_routed_rc_to_design, analyze, read_timing_library
from pijl_silicon.sta.model import TimingLibrary

ROOT=Path(sys.argv[1]); ROOT.mkdir(parents=True,exist_ok=True)
REV=sys.argv[2]
PDKROOT=Path('/opt/pdks')
SPECS={
 'gf180mcu':dict(variant='gf180mcuA',vdd=1.8,models=['.include /opt/pdks/gf180mcuA/libs.tech/ngspice/design.ngspice','.lib /opt/pdks/gf180mcuA/libs.tech/ngspice/sm141064.ngspice typical'],cwd='/opt/pdks/gf180mcuA/libs.tech/ngspice'),
 'sky130':dict(variant='sky130A',vdd=1.8,models=['.lib /opt/pdks/sky130A/libs.tech/ngspice/sky130.lib.spice tt'],cwd='/opt/pdks/sky130A/libs.tech/ngspice'),
 'ihp-sg13g2':dict(variant='ihp-sg13g2',vdd=1.2,models=['.include /opt/pdks/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moslv_mod.lib','.lib /opt/pdks/ihp-sg13g2/libs.tech/ngspice/models/cornerMOSlv.lib mos_tt'],cwd=None),
}
OSDI=('psp103','psp103_nqs','r3_cmc','mosvar','cap_cmomi','cap_cmomf')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,obj): Path(p).write_text(json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+'\n')
def characterized(lib,cell):
 out=next(iter({o for c,o in lib.arcs if c==cell}))
 arcs=[a for a in lib.arcs[(cell,out)] if a.propagating and not a.conditional]
 assert arcs, (cell,out)
 inp=max(t.index_1[0] for a in arcs for t in (*a.delay.values(),*a.transition.values()))*lib.time_unit_s
 load=max(t.index_2[0] for a in arcs for t in (*a.delay.values(),*a.transition.values()))*lib.capacitance_unit_f
 return out,arcs,inp,load

def build(family,design_name='nand2',version=None):
 version=version or 'v2'
 source=Path(f'designs/{design_name}/{version}/{family}.json').resolve()
 design=json.loads(source.read_text()); process=pdk.load(family); lib=read_timing_library(process.cell_lib_path)
 cell=design['cells'][0]; out,arcs,input_slew,load=characterized(lib,cell['kind'])
 cell_id=cell['id']; outpin=cell['physical']['pin_map']['out']
 selected_output=next(load_ep['pin'] for n in design['nets'] if any(d.get('cell')==cell_id and d.get('pin')==outpin for d in n['drivers']) for load_ep in n['loads'] if 'pin' in load_ep)
 work=ROOT/family; work.mkdir(exist_ok=True)
 placement=place(process,design,seed=23 if family=='gf180mcu' else 0,iterations=0)
 placed=work/'placement.def'; placed.write_text(placement.dumps_def())
 routed=route_file(placed,process,seed=23 if family=='gf180mcu' else 0,def_output=work/'routed.def',json_output=work/'route.json',gds_output=work/'routed.gds')
 extracted=extract_file(work/'routed.gds',process,top=routed.document.design,spice_output=work/'extracted.spice',json_output=work/'extract.json')
 rc=extract_routed_rc(routed,work/'routed.gds',process); dump(work/'rc.json',rc)
 aligned=align_routed_rc_to_design(rc,design); dump(work/'aligned-rc.json',aligned)
 output_loads={p['name']:load for p in design['outputs']}
 report=analyze(source,process,parasitics=aligned,input_slew_s=input_slew,output_loads_f=output_loads)
 dump(work/'sta.json',report)
 meta=dict(family=family,design=design_name,version=version,source=str(source),source_sha256=sha(source),top=routed.document.design,cell=cell['kind'],cell_id=cell_id,pin_map=cell['physical']['pin_map'],output_pin=out,selected_input='a',selected_output=selected_output,input_slew_s=input_slew,output_load_f=load,output_loads_f=output_loads,derate=float(lib.thresholds['slew_derate_from_library']),vdd=SPECS[family]['vdd'],route_metrics=routed.metrics,inputs={n:sha(work/n) for n in ('routed.gds','extracted.spice','rc.json','aligned-rc.json','sta.json')})
 dump(work/'meta.json',meta)
 make_deck(work,meta,rc,design)
 return meta


def add_sky130_wrapper(lines,sub):
 if not any(x.startswith('.subckt ') for x in sub.splitlines()): raise ValueError('missing extracted subcircuit')
 # Bind raw extracted devices to installed four-terminal model wrappers explicitly.
 # Replace only the two exact model tokens in XM lines, never PDK files.
 for line in sub.splitlines():
  if line.startswith('*') or line.startswith('.ends'): continue
  if line.lower().startswith('.subckt '):
   lines.append('.subckt '+line.split()[1]+'_MODELLED '+' '.join(line.split()[2:])); continue
  if line.startswith('XM'):
   fields=line.split(); lines.append(' '.join(fields[:5]+[fields[5]]+fields[6:])); continue
  lines.append(line)
 lines.append('.ends')

def assert_balanced_subckts(lines):
 stack=[]
 for number,line in enumerate(lines,1):
  fields=line.split()
  if not fields: continue
  directive=fields[0].lower()
  if directive=='.subckt':
   if len(fields)<2: raise ValueError(f'missing subcircuit name at deck line {number}')
   stack.append((fields[1],number))
  elif directive=='.ends':
   if not stack: raise ValueError(f'unmatched .ends at deck line {number}')
   name,opened=stack.pop()
   if len(fields)>1 and fields[1].lower()!=name.lower():
    raise ValueError(f'.ends {fields[1]} at deck line {number} closes {name} from line {opened}')
 if stack: raise ValueError(f'unclosed subcircuits: {stack}')

def emit_all(rc,node_names,lines,reserved):
 for net in rc['nets']:
  terms=net['terminals']; root=net.get('root')
  root_term=next((t for t,node in terms.items() if node==root),None)
  if root_term is None: raise ValueError(('missing root',net['name'],root,terms))
  root_node='n'+str(len(node_names))
  for n in net['nodes']:
   nid=n['id']; name=root_node if nid==root else 'n'+str(len(node_names))
   node_names[(net['name'],nid)]=name
   c=float(n['capacitance_farad']); assert math.isfinite(c) and c>=0
   if c: lines.append(f'C_{name} {name} 0 {c:.17g}')
  for j,e in enumerate(net['edges']):
   r=float(e['resistance_ohm']); assert math.isfinite(r) and r>=0
   lines.append(f'R_ALL_{net["name"].replace("/","_")}_{j} {node_names[(net["name"],e["from"])]} {node_names[(net["name"],e["to"])]} {r:.17g}')

def make_deck(work,meta,rc,design):
 family=meta['family']; spec=SPECS[family]; top=meta['top']
 sub=(work/'extracted.spice').read_text(); line=next(x for x in sub.splitlines() if x.lower().startswith('.subckt ')); ports=line.split()[2:]
 supply_names={'VDD':('vdd',meta['vdd']),'VNW':('vnw',meta['vdd']),'VPWR':('vdd',meta['vdd']),'VPB':('vpb',meta['vdd']),'VSS':('vss',0.0),'VGND':('vss',0.0),'VNB':('vnb',0.0),'VPW':('vpw',0.0)}
 lines=[f'* Extracted {family} selected single-input path; no candidate fitting.', '.temp 25',*spec['models']]
 if family=='sky130':
  model_names={}
  for dev in ('nfet','pfet'):
   source=Path(f'/opt/pdks/sky130A/libs.ref/sky130_fd_pr/spice/sky130_fd_pr__{dev}_01v8__tt.pm3.spice').read_text()
   blocks=re.split(r'(?=^\.model )',source,flags=re.M)
   for block in blocks:
    lm=re.search(r'lmin = ([^ ]+) lmax = ([^ ]+) wmin = ([^ ]+) wmax = ([^\n]+)',block)
    if not lm: continue
    lo,hi,wlo,whi=map(float,lm.groups()); target_w=0.65e-6 if dev=='nfet' else 0.42e-6
    if lo<=0.15e-6<hi and wlo<=target_w<whi:
     # A model bin is not a subcircuit: omit only the PDK wrapper's closing .ends.
     end=re.search(r'^\.ends(?:\s|$)',block,flags=re.M)
     if end: block=block[:end.start()]
     block=block.replace('sky130_fd_pr__'+dev+'_01v8__model.','sky130_'+dev+'_sta_bin_',1)
     model_names[dev]=block.splitlines()[0].split()[1]
     lines.extend(block.splitlines()); break
   else: raise ValueError('no exact model bin '+dev)
 if family=='sky130':
  # Preserve exact geometry but bind to the installed bin copied verbatim above.
  sub=re.sub(r'(?<= sky130_fd_pr__)nfet_01v8(?= )','nfet_01v8',sub)
  for line in sub.splitlines():
   if line.lower().startswith('.subckt '):
    fields=line.split(); lines.append('.subckt '+fields[1]+'_MODELLED '+' '.join(fields[2:])); continue
   if line.startswith('XM'):
    fields=line.split(); dev='nfet' if 'nfet_01v8' in fields[5] else 'pfet'; fields[5]=model_names[dev]; lines.append('M'+fields[0][2:]+' '+' '.join(fields[1:5]+fields[5:])); continue
   lines.append(line)
 else: lines.append(f'.include {work / "extracted.spice"}')
 for node,v in sorted({v for v in supply_names.values()}): lines.append(f'V_{node} {node} 0 {v:.17g}')
 full=meta['input_slew_s']/(0.4*meta['derate']); rise0=100e-12; rise1=rise0+full; fall0=1000e-12; fall1=fall0+full
 node_names={}; emit_all(rc,node_names,lines,set())
 def terminal_node(term):
  matches=[node_names[(n['name'],n['terminals'][term])] for n in rc['nets'] if term in n['terminals']]
  if len(matches)!=1: raise ValueError((term,matches))
  return matches[0]
 primary_inputs=[p['name'] for p in design['inputs']]; primary_outputs=[p['name'] for p in design['outputs']]
 signal_nodes={p:terminal_node('PIN/'+p) for p in primary_inputs+primary_outputs}
 physical_to_logical={physical:(meta['selected_output'] if logical=='out' else logical) for c in design['cells'] for logical,physical in c['physical']['pin_map'].items()}
 binding={}
 for p in ports:
  if p in supply_names: binding[p]=supply_names[p][0]
  elif p in signal_nodes: binding[p]=signal_nodes[p]
  elif p in physical_to_logical: binding[p]=signal_nodes[physical_to_logical[p]]
 if set(binding)!=set(ports): raise ValueError((ports,binding,primary_inputs,primary_outputs))
 selected=meta['selected_input']
 for p in primary_inputs:
  node=signal_nodes[p]
  if p==selected: lines.append(f'VIN {node} 0 PWL(0 0 {rise0:.17g} 0 {rise1:.17g} {meta["vdd"]:.17g} {fall0:.17g} {meta["vdd"]:.17g} {fall1:.17g} 0 2n 0)')
  else: lines.append(f'VSTATIC_{p} {node} 0 {meta["vdd"]:.17g}')
 lines.append(f'XDUT {" ".join(binding[p] for p in ports)} {top}{"_MODELLED" if family=="sky130" else ""}')
 for p in primary_outputs:
  lines.append(f'CLOAD_{p} {signal_nodes[p]} 0 {meta["output_loads_f"][p]:.17g}')
 for j,c in enumerate(rc.get('coupling_capacitances',[])):
  left=node_names[(c['from_net'],c['from_node'])]; right=node_names[(c['to_net'],c['to_node'])]
  lines.append(f'C_COUPLE_{j} {left} {right} {c["capacitance_farad"]:.17g}')
 cell_id=meta['cell_id']; pmap=meta['pin_map']; inpin=pmap['a']; outpin=pmap['out']
 observed={'a':signal_nodes[selected],'i':terminal_node(f'{cell_id}/{inpin}'),'zn':terminal_node(f'{cell_id}/{outpin}'),'y':signal_nodes[meta['selected_output']]}
 meta.update(rise_s=[rise0,rise1],fall_s=[fall0,fall1],ports=ports,binding=binding,observed_nodes=observed)
 lines += ['.control','set wr_singlescale','set wr_vecnames']
 if family=='ihp-sg13g2': lines += [f'pre_osdi /opt/ihp-osdi/{n}.osdi' for n in OSDI]
 lines += ['tran 0.05p 2n 0 0.05p',f'wrdata {work / "wave.dat"} '+ ' '.join(f'v({observed[k]})' for k in ('a','i','zn','y')),'.endc','.end','']
 assert_balanced_subckts(lines)
 (work/'reference.cir').write_text('\n'.join(lines)); dump(work/'meta.json',meta)


def cross(rows,col,level,lo,hi):
 for p,c in zip(rows,rows[1:]):
  a,b=p[col],c[col]
  if a!=b and min(a,b)<=level<=max(a,b):
   t=p[0]+(level-a)/(b-a)*(c[0]-p[0])
   if lo<=t<=hi:return t
 raise ValueError(f'no crossing col={col} level={level} window={lo},{hi}')
def measure(work,meta):
 rows=[]
 for line in (work/'wave.dat').read_text().splitlines():
  try:v=tuple(float(x) for x in line.split())
  except ValueError:continue
  if len(v)==5 and all(math.isfinite(x) for x in v):rows.append(v)
 if len(rows)<100:raise ValueError(f'short wave {len(rows)}')
 result={}
 for transition,start in [('rise',meta['rise_s'][0]),('fall',meta['fall_s'][0])]:
  # output is inverted: input rise -> output fall.
  lo=start-20e-12; hi=start+800e-12
  vals={name:{pct:cross(rows,col,meta['vdd']*pct/100,lo if name in ('a','i') else lo+1e-12,hi) for pct in (30,50,70)} for name,col in [('a',1),('i',2),('zn',3),('y',4)]}
  result[transition]={'input50_s':vals['a'][50],'cell_input50_s':vals['i'][50],'cell_output50_s':vals['zn'][50],'port_output50_s':vals['y'][50], 'path_delay_s':vals['y'][50]-vals['a'][50], 'cell_delay_s':vals['zn'][50]-vals['i'][50], 'input_rc_delay_s':vals['i'][50]-vals['a'][50], 'output_rc_delay_s':vals['y'][50]-vals['zn'][50], 'output_slew_s':abs(vals['y'][70]-vals['y'][30]),'crossings_s':vals}
 return result

def reference(family):
 work=ROOT/family; meta=json.loads((work/'meta.json').read_text()); spec=SPECS[family]
 exe=shutil.which('ngspice'); assert exe
 (work/'.spiceinit').write_text('set ngbehavior=hsa\nset skywaterpdk\nset ng_nomodcheck\n')
 run=subprocess.run([exe,'-b',str(work/'reference.cir')],cwd=work if family=='sky130' else spec['cwd'],text=True,capture_output=True)
 (work/'ngspice.log').write_text(run.stdout+run.stderr)
 if run.returncode or not (work/'wave.dat').exists():raise RuntimeError(f'ngspice {run.returncode}: {(work/"ngspice.log").read_text()[-4000:]}')
 refs=measure(work,meta)
 ref=dict(schema='pijl-silicon-nonforbidden-extracted-ngspice/1',status='complete',source_revision=REV,**meta,command=[exe,'-b',str(work/'reference.cir')],cwd=spec['cwd'],returncode=run.returncode,references=refs,reference_inputs={n:sha(work/n) for n in ('routed.gds','extracted.spice','rc.json','reference.cir','wave.dat')},ngspice_log_sha256=sha(work/'ngspice.log'))
 dump(work/'reference.json',ref); return ref

def compare(family):
 work=ROOT/family; ref=json.loads((work/'reference.json').read_text()); sta=json.loads((work/'sta.json').read_text()); metrics=[]; details={}
 for transition in ('rise','fall'):
  # transition keys are input stimulus edges, so output edge is opposite.
  out_edge='fall' if transition=='rise' else 'rise'
  output=sta['pins'][ref['selected_output']][out_edge]; r=ref['references'][transition]
  cell_arcs=[a for a in sta['arc_delays'] if a.get('cell') and a.get('output_transition')==out_edge and not a.get('conditional',False) and a.get('from','')==ref['cell_id']+'.'+ref['pin_map']['a'] and a.get('to','')==ref['cell_id']+'.'+ref['pin_map']['out']]
  # one nonconditional arc for NAND2 with other input high
  assert len(cell_arcs)==1,(family,transition,cell_arcs)
  arc=cell_arcs[0]
  pairs={'path_delay_s':(output['arrival_s'],r['path_delay_s']),'output_slew_s':(output['slew_s'],r['output_slew_s']),'cell_delay_s':(arc['delay_s'],r['cell_delay_s'])}
  details[transition]={'output_transition':out_edge,'arc_extrapolated':arc.get('extrapolated'),'candidate_raw':arc,'metrics':{m:{'candidate':c,'reference':r,'candidate_minus_reference':c-r,'tolerance_s':max(5e-12,0.1*abs(r)),'pass':abs(c-r)<=max(5e-12,0.1*abs(r))} for m,(c,r) in pairs.items()}}
  metrics.extend(dict(transition=transition,metric=m,candidate=c,reference=r) for m,(c,r) in pairs.items())
 errors=[f'{d["output_transition"]}.{m}: |{v["candidate"]:.17g}-{v["reference"]:.17g}|>{v["tolerance_s"]:.17g}' for d in details.values() for m,v in d['metrics'].items() if not v['pass']]
 comp=dict(schema='pijl-silicon-nonforbidden-extracted-sta-ngspice-comparison/1',source_revision=REV,family=family,design=ref['design'],version=ref['version'],cell=ref['cell'],tolerance={'relative':0.1,'absolute_s':5e-12},metrics=metrics,details=details,errors=errors,agree=not errors and not sta.get('errors'),candidate_valid=not sta.get('errors'),oracle_valid=ref['status']=='complete' and ref['returncode']==0,reference_protocol={k:ref[k] for k in ('input_slew_s','output_load_f','derate','rise_s','fall_s','vdd','command','returncode')},reference_inputs=ref['reference_inputs'],diagnostics=sta.get('diagnostics'))
 dump(work/'comparison.json',comp); return comp

if __name__=='__main__':
 action=sys.argv[3] if len(sys.argv)>3 else 'all'
 families=sys.argv[4:] or list(SPECS)
 for family in families:
  try:
   if action in ('all','build'):build(family,os.environ.get('STA_DESIGN','nand2'),os.environ.get('STA_VERSION','v2'))
   if action in ('all','reference'):reference(family)
   if action in ('all','compare'):
    c=compare(family);print(json.dumps({'family':family,'agree':c['agree'],'errors':c['errors'],'details':c['details']},indent=2),flush=True)
  except Exception as e:
   dump(ROOT/f'{family}-error.json',{'family':family,'action':action,'error':str(e),'traceback':traceback.format_exc()});print(family,'ERROR',e,flush=True);traceback.print_exc()
