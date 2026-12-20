from __future__ import annotations
import argparse, concurrent.futures, hashlib, json, os, time, traceback
from pathlib import Path
from pijl_silicon.sim.diagnose import real_cell_dc_report, compare_independent_dc
from pijl_silicon.sim.transient import sequential_events, compare_transient_levels
from ngspice_cell_dc import reference as dc_reference
from ngspice_transient import reference as tran_reference

ROOT=Path('/opt/pdks')

def slim_reference(ref):
    # Preserve process/parser provenance without duplicating raw stdout in every report.
    return {k:v for k,v in ref.items() if k not in ('output_tail','measured')}

def comb_one(pdk,item,raw):
    cell=item['cell']; inputs=tuple(item['inputs']); outputs=tuple(item['outputs'])
    vectors=[{k:int(v) for k,v in row['inputs'].items()} for row in item['vectors']]
    observations=tuple((p,p) for p in outputs)
    record={'family':item['family'],'cell':cell,'kind':'combinational','analysis':'independent-ngspice-dc',
            'input_vector_count':len(vectors),'observation_count':len(vectors)*len(outputs),
            'passed_vectors':0,'failed_vectors':0,'not_run_vectors':0,'errors':[]}
    try:
        candidate=real_cell_dc_report(pdk,cell,vectors,dict(observations),root=ROOT)
        ref=dc_reference(ROOT,pdk,cell,inputs,vectors,observations,evidence=raw)
        record['reference']=slim_reference(ref)
        record['candidate_converged_vectors']=sum(bool(r['converged']) for r in candidate['measured'])
        if not ref['valid']:
            record['not_run_vectors']=len(vectors); record['errors']=list(ref['errors']); record['status']='not-run'
        else:
            supply=ref['supply_volts']
            comp=compare_independent_dc(candidate,ref,low_volts=.2*supply,high_volts=.8*supply)
            record['mismatch_count']=comp['mismatch_count']
            for row in comp['measured']:
                good=row['converged'] and all(x['matches'] for x in row['observations'].values())
                record['passed_vectors' if good else 'failed_vectors']+=1
            record['mismatches']=[{'index':r['index'],'inputs':r['inputs'],'observations':r['observations']}
                                  for r in comp['measured'] if not r['converged'] or not all(x['matches'] for x in r['observations'].values())]
            record['status']='pass' if record['failed_vectors']==0 and record['passed_vectors']==len(vectors) else 'fail'
    except Exception as exc:
        record.update(status='not-run',not_run_vectors=len(vectors),errors=[f'{type(exc).__name__}: {exc}'],traceback=traceback.format_exc())
    return record

def seq_one(pdk,item,raw):
    cell=item['cell']; outputs=tuple(item['outputs']); observations={p:p for p in outputs}
    total=sum(len(c['initialization'])+len(c['vectors']) for c in item['cases'])
    record={'family':item['family'],'cell':cell,'kind':'sequential','analysis':'independent-ngspice-persistent-transient',
            'input_vector_count':total,'observation_count':total*len(outputs),
            'passed_vectors':0,'failed_vectors':0,'not_run_vectors':0,'errors':[],'cases':[]}
    try:
        for case in item['cases']:
            events=[r['inputs'] for r in case['initialization']+case['vectors']]
            events=[{k:int(v) for k,v in e.items()} for e in events]
            cr={'case':case['case'],'input_vector_count':len(events),'passed_vectors':0,'failed_vectors':0,'not_run_vectors':0,'errors':[]}
            try:
                candidate=sequential_events(pdk,cell,events,observations,sample_offsets_s=(8e-9,),event_period_s=10e-9,pdk_root=ROOT)
                ref=tran_reference(ROOT,pdk,cell,tuple(candidate['inputs']),events,tuple(observations.items()),
                                   sample_offsets_s=(8e-9,),event_period_s=10e-9,evidence=raw/case['case'],timeout_s=240)
                cr['reference']=slim_reference(ref)
                if not ref['valid']:
                    cr['not_run_vectors']=len(events); cr['errors']=list(ref['errors']); cr['status']='not-run'
                else:
                    supply=ref['supply_volts']
                    comp=compare_transient_levels(candidate,ref,low_volts=.2*supply,high_volts=.8*supply)
                    by_event={i:[] for i in range(len(events))}
                    for mismatch in comp['mismatches']: by_event[mismatch['event']].append(mismatch)
                    cr['mismatch_count']=comp['mismatch_count']
                    cr['mismatches']=comp['mismatches']
                    for i,row in enumerate(candidate['measured']):
                        good=row['converged'] and not by_event[i]
                        cr['passed_vectors' if good else 'failed_vectors']+=1
                    cr['status']='pass' if cr['failed_vectors']==0 and cr['passed_vectors']==len(events) else 'fail'
            except Exception as exc:
                cr.update(status='not-run',not_run_vectors=len(events),errors=[f'{type(exc).__name__}: {exc}'],traceback=traceback.format_exc())
            for k in ('passed_vectors','failed_vectors','not_run_vectors'): record[k]+=cr[k]
            record['cases'].append(cr)
        record['status']=('pass' if record['passed_vectors']==total else 'fail' if record['failed_vectors'] else 'not-run')
        if record['not_run_vectors'] and record['status']=='pass': record['status']='fail'
    except Exception as exc:
        record.update(status='not-run',not_run_vectors=total,errors=[f'{type(exc).__name__}: {exc}'],traceback=traceback.format_exc())
    return record

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('matrix'); ap.add_argument('output'); ap.add_argument('--raw'); ap.add_argument('--workers',type=int,default=3); ap.add_argument('--only',action='append'); args=ap.parse_args()
    matrix=json.loads(Path(args.matrix).read_text()); pdk=matrix['pdk']; items=matrix['families']
    if args.only: items=[x for x in items if x['family'] in args.only]
    raw=Path(args.raw) if args.raw else None
    started=time.time()
    def run(item):
        t=time.time()
        r=(comb_one if not item.get('cases') else seq_one)(pdk,item,raw/item['family'] if raw else None)
        r['elapsed_s']=time.time()-t
        print(pdk,matrix['mode'],item['family'],r['status'],r['passed_vectors'],r['failed_vectors'],r['not_run_vectors'],f"{r['elapsed_s']:.2f}s",flush=True)
        return r
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool: records=list(pool.map(run,items))
    out={'schema':'pijl-silicon-independent-ngspice-family-matrix-evidence/1','source_matrix':str(args.matrix),
         'source_matrix_sha256':hashlib.sha256(Path(args.matrix).read_bytes()).hexdigest(),'pdk':pdk,'mode':matrix['mode'],
         'source_liberty_summary':matrix['summary'],'selection':matrix['selection'],'external_oracle':'ngspice real installed PDK models',
         'agreement_scope':'settled DC levels and persistent transient settled levels only; no delay/waveform/IRSIM/stage/parity claim',
         'thresholds':'0.2*VDD below low; 0.8*VDD above high; unchanged existing comparator',
         'family_count':len(records),'passed_families':sum(r['status']=='pass' for r in records),'failed_families':sum(r['status']=='fail' for r in records),'not_run_families':sum(r['status']=='not-run' for r in records),
         'input_vector_count':sum(r['input_vector_count'] for r in records),'passed_vectors':sum(r['passed_vectors'] for r in records),'failed_vectors':sum(r['failed_vectors'] for r in records),'not_run_vectors':sum(r['not_run_vectors'] for r in records),
         'elapsed_s':time.time()-started,'families':records}
    Path(args.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('SUMMARY',json.dumps({k:v for k,v in out.items() if k!='families'},indent=2),flush=True)
if __name__=='__main__': main()
