#!/usr/bin/env python3
"""Bounded exhaustive combinational equivalence for fanout-normalized exports."""
from __future__ import annotations
import argparse,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class Graph:
    def __init__(self,doc):
        self.doc=doc
        self.input_bits=[]
        for p in doc['inputs']:
            self.input_bits.extend((p['name'],lane) for lane in range(p['width']))
        self.outputs=[(p['name'],lane) for p in doc['outputs'] for lane in range(p['width'])]
        self.source={}; self.fanout={}; self.loads=set()
        for net in doc['nets']:
            for d in net['drivers']:
                key=(d.get('cell','PIN'),d['pin'],d.get('lane',0))
                self.source[key]=net['name']
            for d in net['loads']:
                key=(d.get('cell','PIN'),d['pin'],d.get('lane',0))
                if key in self.fanout:raise ValueError(f'duplicate load {key}')
                self.fanout[key]=net['name']; self.loads.add(key)
        self.cells={c['id']:c for c in doc['cells']}
        self.input_nets={}
        for key in self.input_bits:
            matches=[n['name'] for n in doc['nets'] if any('cell' not in d and d['pin']==key[0] and d.get('lane',0)==key[1] for d in n['drivers'])]
            if len(matches)!=1:raise ValueError(f'input source {key}: {matches}')
            self.input_nets[key]=matches[0]
    def evaluate(self,inputs):
        # Memoized DAG traversal: O(cells + nets) per vector, not fixed-point
        # rescanning. Both source and normalized graphs use identical inputs.
        vals={key:(inputs[key[0]]>>key[1])&1 for key in self.input_bits}
        cache={}; cache_net={}
        byname={n['name']:n for n in self.doc['nets']}
        def sig(key):
            if key in vals:return vals[key]
            if key in cache:return cache[key]
            cell=self.cells.get(key[0])
            if cell is None:
                for n in self.doc['nets']:
                    if any('cell' not in d and (d['pin'],d.get('lane',0))==key for d in n['loads']):
                        return netval(n['name'])
                raise ValueError(f'no output source {key}')
            args=[netval(self.fanout[(key[0],pin,0)]) for pin in cell['pins']['ins']]
            kind=cell['kind'];a=args[0]
            v={'NOT':1-a,'BUF':a,'AND':a&args[1],'OR':a|args[1],
               'NAND':1-(a&args[1]),'XOR':a^args[1]}[kind]
            cache[key]=v;return v
        def netval(name):
            if name in cache_net:return cache_net[name]
            value=0
            for d in byname[name]['drivers']:
                v=sig((d.get('cell','PIN'),d['pin'],d.get('lane',0)))
                if v!=value:
                    if value:raise ValueError(f'multiple conflicting drivers {name}')
                    value=v
            cache_net[name]=value;return value
        return {key:sig(key) for key in self.outputs}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('names',nargs='*',default=['mux_tree','decoder','alu'])
    args=ap.parse_args();report=[]
    for name in args.names:
        start=time.monotonic();a=json.loads((ROOT/name/'v1/generic.json').read_text());b=json.loads((ROOT/name/'v2/generic.normalized.json').read_text())
        ga,gb=Graph(a),Graph(b)
        if ga.input_bits!=gb.input_bits or ga.outputs!=gb.outputs:raise AssertionError('port mismatch')
        count=0
        for vector in range(1<<len(ga.input_bits)):
            inputs={};offset=0
            for p in a['inputs']:
                inputs[p['name']]=(vector>>offset)&((1<<p['width'])-1);offset+=p['width']
            if ga.evaluate(inputs)!=gb.evaluate(inputs):raise AssertionError(f'{name}: mismatch at {vector}')
            count+=1
        elapsed=time.monotonic()-start
        report.append({'design':name,'completed_vectors':count,'total_vectors':1<<len(ga.input_bits),'seconds':round(elapsed,6),'ok':True})
        print(json.dumps(report[-1],sort_keys=True),flush=True)
    print(json.dumps({'ok':True,'designs':report,'total_completed_vectors':sum(x['completed_vectors'] for x in report)},sort_keys=True))
if __name__=='__main__':main()
