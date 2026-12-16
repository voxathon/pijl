#!/usr/bin/env python3
"""Exhaustive DAG equivalence for append-only normalized exports.

Every Boolean value in the bit-parallel evaluator is one Python integer whose
bit N is the value for exhaustive input vector N.  Thus a reported run covers
all ``2 ** input_count`` vectors; it does not sample or truncate the space.
The scalar evaluator is retained and cross-checks every vector for small
spaces, providing an independent implementation check of the bit patterns.
"""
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

    @staticmethod
    def _gate(kind,args,mask=None):
        a=args[0]
        if kind == 'NOT': return mask-a if mask is not None else 1-a
        if kind == 'BUF': return a
        if kind == 'AND': return a & args[1]
        if kind == 'OR': return a | args[1]
        if kind == 'NAND':
            value=a & args[1]
            return mask-value if mask is not None else 1-value
        if kind == 'XOR': return a ^ args[1]
        raise ValueError(kind)

    def evaluate(self,packed):
        values={('PIN',name,lane):(value>>lane)&1 for (name,width),value in packed for lane in range(width)}
        cells={};nets={}; active_nets=set()
        def sig(key):
            if key in values:return values[key]
            if key in cells:return cells[key]
            cell=self.cells.get(key[0])
            if cell is None:return netval(self.output_net[key])
            args=[netval(self.load_net[(key[0],pin,0)]) for pin in cell['pins']['ins']]
            v=self._gate(cell['kind'],args)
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

    def input_patterns(self):
        """Return exact bit-parallel inputs in vector-index bit order."""
        total=1<<len(self.inputs)
        mask=(1<<total)-1
        values={}
        for index,key in enumerate(self.inputs):
            block=1<<index
            period=block<<1
            # Bits at multiples of period, expanded to a block of ones at
            # ``block`` within each period.  No arithmetic truncation occurs.
            repetitions=mask//((1<<period)-1)
            values[key]=repetitions*(((1<<block)-1)<<block)
        return values,mask

    def evaluate_bit_parallel(self,values,mask):
        """Evaluate every vector simultaneously with exact integer bits."""
        values=dict(values)
        cells={};nets={};active_nets=set()
        def sig(key):
            if key in values:return values[key]
            if key in cells:return cells[key]
            cell=self.cells.get(key[0])
            if cell is None:return netval(self.output_net[key])
            args=[netval(self.load_net[(key[0],pin,0)]) for pin in cell['pins']['ins']]
            v=self._gate(cell['kind'],args,mask)
            cells[key]=v;return v
        def netval(name):
            if name in nets:return nets[name]
            if name in active_nets:raise ValueError(f'combinational cycle {name}')
            active_nets.add(name)
            value=0
            for d in self.byname[name]['drivers']:
                v=sig(endpoint(d))
                if v!=value:
                    if value:raise ValueError(f'conflicting drivers {name}')
                    value=v
            active_nets.remove(name);nets[name]=value;return value
        return {key:sig(key) for key in self.outputs}


def packed_vector(input_ports,vector):
    packed=[];offset=0
    for port,width in input_ports:
        packed.append(((port,width),(vector>>offset)&((1<<width)-1)));offset+=width
    return packed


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
        total=1<<len(ga.inputs)
        patterns,mask=ga.input_patterns()
        got_a=ga.evaluate_bit_parallel(patterns,mask)
        got_b=gb.evaluate_bit_parallel(patterns,mask)
        if got_a!=got_b:
            for key in ga.outputs:
                difference=got_a[key]^got_b[key]
                if difference:
                    vector=(difference&-difference).bit_length()-1
                    raise AssertionError(f'{name}: mismatch at {vector}, output {key}')
            raise AssertionError(f'{name}: output mismatch')
        scalar_checked=0
        if total<=256:
            for vector in range(total):
                packed=packed_vector(ga.input_ports,vector)
                if ga.evaluate(packed)!=gb.evaluate(packed):
                    raise AssertionError(f'{name}: scalar mismatch at {vector}')
                lane=0
                for key in ga.outputs:
                    port,width=ga.doc['outputs'][0]['name'],1
                    # Output keys are ordered lanes; compare the corresponding
                    # bit without relying on port packing conventions.
                    if ((got_a[key]>>vector)&1)!=ga.evaluate(packed)[key]:
                        raise AssertionError(f'{name}: bit-parallel mismatch at {vector}, {key}')
                    lane+=1
                scalar_checked+=1
        elapsed=time.monotonic()-start
        item={'design':name,'completed_vectors':total,'total_vectors':total,
              'scalar_crosscheck_vectors':scalar_checked,
              'method':'exact_bit_parallel_all_vectors','seconds':round(elapsed,6),'ok':True}
        report.append(item);print(json.dumps(item,sort_keys=True),flush=True)
    print(json.dumps({'ok':True,'designs':report,'total_completed_vectors':sum(x['completed_vectors'] for x in report)},sort_keys=True))
if __name__=='__main__':main()
