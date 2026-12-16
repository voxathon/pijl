#!/usr/bin/env python3
"""Exhaustive, memoized DAG equivalence for append-only normalized exports."""
from __future__ import annotations
import argparse,json,time,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def endpoint(e):
    if 'cell' in e: return (e['cell'],e['pin'],e.get('lane',0))
    match=re.fullmatch(r'(.+)\[(\d+)\]',e['pin'])
    return ('PIN',match.group(1),int(match.group(2))) if match else ('PIN',e['pin'],e.get('lane',0))


class Graph:
    def __init__(self,doc):
        self.doc=doc
        self.input_ports=[(p['name'],p['width']) for p in doc['inputs']]
        self.inputs=[('PIN',p['name'],lane) for p in doc['inputs'] for lane in range(p['width'])]
        self.outputs=[('PIN',p['name'],lane) for p in doc['outputs'] for lane in range(p['width'])]
        self.cells={c['id']:c for c in doc['cells']}
        self.byname={n['name']:n for n in doc['nets']}
        self.load_net={};self.output_net={}
        for n in doc['nets']:
            for e in n['loads']:
                key=endpoint(e)
                if key in self.load_net:raise ValueError(f'duplicate load {key}')
                self.load_net[key]=n['name']
                if 'cell' not in e:self.output_net[key]=n['name']
    def evaluate(self,packed):
        values={('PIN',name,lane):(value>>lane)&1 for (name,width),value in packed for lane in range(width)}
        cells={};nets={}; active_nets=set()
        def sig(key):
            if key in values:return values[key]
            if key in cells:return cells[key]
            cell=self.cells.get(key[0])
            if cell is None:return netval(self.output_net[key])
            args=[netval(self.load_net[(key[0],pin,0)]) for pin in cell['pins']['ins']]
            a=args[0];kind=cell['kind']
            if kind == 'NOT': v = 1-a
            elif kind == 'BUF': v = a
            elif kind == 'AND': v = a & args[1]
            elif kind == 'OR': v = a | args[1]
            elif kind == 'NAND': v = 1-(a & args[1])
            elif kind == 'XOR': v = a ^ args[1]
            else: raise ValueError(kind)
            cells[key]=v;return v
        def netval(name):
            if name in nets:return nets[name]
            if name in active_nets: raise ValueError(f'combinational cycle {name}')
            active_nets.add(name)
            value=0
            for d in self.byname[name]['drivers']:
                v=sig(endpoint(d))
                if v!=value:
                    if value:raise ValueError(f'conflicting drivers {name}')
                    value=v
            active_nets.remove(name); nets[name]=value;return value
        return {key:sig(key) for key in self.outputs}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('names',nargs='*',default=['mux_tree','decoder','alu'])
    args=ap.parse_args();report=[]
    for name in args.names:
        start=time.monotonic()
        a=json.loads((ROOT/name/'v1/generic.json').read_text())
        b=json.loads((ROOT/name/'v2/generic.normalized.json').read_text())
        ga,gb=Graph(a),Graph(b)
        if ga.inputs!=gb.inputs or ga.outputs!=gb.outputs:raise AssertionError('port mismatch')
        count=0;total=1<<len(ga.inputs)
        for vector in range(total):
            packed=[];offset=0
            for port,width in ga.input_ports:
                packed.append(((port,width),(vector>>offset)&((1<<width)-1)));offset+=width
            if ga.evaluate(packed)!=gb.evaluate(packed):raise AssertionError(f'{name}: mismatch at {vector}')
            count+=1
        elapsed=time.monotonic()-start
        item={'design':name,'completed_vectors':count,'total_vectors':total,'seconds':round(elapsed,6),'ok':True}
        report.append(item);print(json.dumps(item,sort_keys=True),flush=True)
    print(json.dumps({'ok':True,'designs':report,'total_completed_vectors':sum(x['completed_vectors'] for x in report)},sort_keys=True))
if __name__=='__main__':main()
