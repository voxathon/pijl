from pathlib import Path
import sys,json,importlib,subprocess,os,hashlib,shlex
ROOT=Path.cwd(); sys.path.insert(0,str(ROOT/'packages/pijl-silicon/src')); sys.path.insert(0,str(ROOT/'packages/pijl-silicon/oracle'))
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.place.defout import text
from pijl_silicon.route import route_file
from pijl_silicon.extract import extract
from pijl_silicon.extract.rc import extract_routed_rc
import extraction_probe,environment

def probe(family,kind,seed=0):
 out=Path('/tmp/extract-1c91')/f'{family}-{kind}';out.mkdir(parents=True,exist_ok=True)
 p=pdk.load(family,root=Path('/opt/pdks'));design=json.loads((ROOT/f'packages/pijl-silicon/designs/{kind}/v1/generic.json').read_text())
 placed=place(p,design,seed=seed,iterations=0);defio=importlib.import_module('pijl_silicon.io.def');gds=out/'routed.gds'
 routed=route_file(defio.parse(text(placed)),p,gds_output=gds,def_output=out/'routed.def',json_output=out/'route.json',seed=seed)
 try:
  result=extract(gds,p,top=routed.document.design);(out/'ours.spice').write_text(result.spice());(out/'ours.json').write_text(result.json());ourerr=None
 except Exception as error:
  result=None;ourerr=f'{type(error).__name__}: {error}'
 try:
  rc=extract_routed_rc(routed,gds,p);(out/'ours-rc.json').write_text(json.dumps(rc,indent=2,sort_keys=True));rcerr=None
 except Exception as error:
  rc={};rcerr=f'{type(error).__name__}: {error}'
 variant=environment.variant_root(Path('/opt/pdks'),family);item=environment.INSTALLED[family];rcfile=variant/'libs.tech/magic'/f"{item['variant']}.magicrc";top=routed.document.design
 def magic(name,body):
  output=out/f'{name}.spice';script=f'gds read {{{gds}}}\nload {{{top}}}\nselect top cell\n'+body.replace('@OUTPUT@',str(output));(out/f'{name}.tcl').write_text(script)
  run=subprocess.run(['/usr/local/bin/magic','-dnull','-noconsole','-rcfile',str(rcfile)],input=script,cwd=out,env={**os.environ,'PDK_ROOT':str(variant.parent)},text=True,capture_output=True,timeout=240)
  stream=run.stdout+run.stderr;(out/f'{name}.log').write_text(stream);txt=output.read_text(errors='replace') if output.exists() else ''
  return run,stream,txt
 run,stream,mtxt=magic('magic-device','extract all\next2spice lvs\next2spice -o {@OUTPUT@}\nquit -noprompt\n')
 mp=extraction_probe.parse_spice(mtxt,top);op=extraction_probe.parse_spice(result.spice(),top) if result is not None else {'ports':None,'devices':[]}
 def devs(x):return [d for d in x['devices'] if any(q in d['model'].lower() for q in ('fet','nmos','pmos'))]
 a,b=devs(mp),devs(op);m=[]
 if len(a)!=len(b):m.append(f'device count Magic={len(a)} ours={len(b)}')
 for i,(x,y) in enumerate(zip(a,b)):
  for k in ('model','terminals','w_um','l_um'):
   if x[k]!=y[k]:m.append(f'device {i} {k}: Magic={x[k]!r} ours={y[k]!r}')
 report={'magic_valid':run.returncode==0 and bool(mtxt) and 'exttospice finished.' in stream and mp['ports'] is not None,'ours_valid':op['ports'] is not None,'ours_error':ourerr,'rc_error':rcerr,'agree':not m and bool(a),'mismatches':m,'magic':mp,'ours':op};(out/'devices-compare.json').write_text(json.dumps(report,indent=2,sort_keys=True))
 ext=out/f'{top}.ext';run2,stream2,mrc=magic('magic-rc','extract path .\nextract do local\nextract do aliases\nextract do coupling\nextract do lumped\nextract all\next2spice lvs\next2spice cthresh 0\next2spice rthresh 0\next2spice -o {@OUTPUT@}\nputs "ORACLE_DONE"\nquit -noprompt\n')
 exttext=ext.read_text() if ext.exists() else '';(out/'magic.ext').write_text(exttext)
 # Raw independent .ext inventory; do not use aggregate parser that assumes merged endpoints.
 nodes={};caps=[];res=[]
 for line in exttext.splitlines():
  f=shlex.split(line)
  if not f:continue
  if f[0] in ('node','substrate'):nodes[f[1]]={'kind':f[0],'r_mohm':f[2],'c_af':f[3],'layer':f[6]}
  elif f[0]=='cap':caps.append({'nodes':f[1:3],'c_af':f[3],'missing_endpoints':[x for x in f[1:3] if x not in nodes]})
  elif f[0]=='resist':res.append({'nodes':f[1:3],'r_mohm':f[3]})
 # Flatten independently in Magic so leaf devices and complete RC can be compared.
 flat='__pijl_flat';frun,fstream,ftxt=magic('magic-flat',f'flatten {flat}\nload {flat}\nextract all\next2spice lvs\next2spice -o {{@OUTPUT@}}\nquit -noprompt\n')
 fp=extraction_probe.parse_spice(ftxt,'x__pijl_flat');fa=devs(fp);fb=devs(op);fm=[]
 if len(fa)!=len(fb):fm.append(f'device count Magic={len(fa)} ours={len(fb)}')
 for i,(x,y) in enumerate(zip(fa,fb)):
  for k in ('model','terminals','w_um','l_um'):
   if x[k]!=y[k]:fm.append(f'device {i} {k}: Magic={x[k]!r} ours={y[k]!r}')
 flatreport={'magic_valid':frun.returncode==0 and bool(ftxt) and 'exttospice finished.' in fstream and fp['ports'] is not None,'ours_valid':op['ports'] is not None,'agree':bool(fa) and not fm and op['ports'] is not None,'mismatches':fm,'magic':fp,'ours':op};(out/'devices-flat-compare.json').write_text(json.dumps(flatreport,indent=2,sort_keys=True))
 summary={'family':family,'kind':kind,'seed':seed,'design':top,'gds_sha256':hashlib.sha256(gds.read_bytes()).hexdigest(),'route_metrics':routed.metrics,'devices':report,'devices_flat':{k:flatreport[k] for k in ('magic_valid','ours_valid','agree','mismatches')},'magic_rc':{'returncode':run2.returncode,'valid':run2.returncode==0 and bool(exttext) and 'ORACLE_DONE' in stream2 and 'exttospice finished.' in stream2,'nodes':nodes,'couplings':caps,'resistors':res,'spice_capacitor_lines':[x for x in mrc.splitlines() if x.strip().lower().startswith('c')],'spice_resistor_lines':[x for x in mrc.splitlines() if x.strip().lower().startswith('r')]},'ours_rc':rc,'log_tail':stream2[-4000:]};(out/'summary.json').write_text(json.dumps(summary,indent=2,sort_keys=True))
 print(json.dumps({k:summary[k] for k in ('family','kind','seed','gds_sha256','route_metrics','devices')},indent=2));print('MAGIC_RC',summary['magic_rc']['valid'],'nodes',len(nodes),'caps',len(caps),'res',len(res),'missing caps',sum(bool(x['missing_endpoints']) for x in caps));print('OUTPUT',out)
if __name__ == '__main__':
 for spec in sys.argv[1:]:
  f,k,*s=spec.split(':')
  try:probe(f,k,int(s[0]) if s else 0)
  except Exception as e:
   import traceback;traceback.print_exc();print('PROBE_FAILED',spec,type(e).__name__,str(e))
