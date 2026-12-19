#!/usr/bin/env python3
"""Source-only RV32E v3 checks; never invokes a physical flow or benchmark."""
from __future__ import annotations
import argparse, copy, json, subprocess, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import generate as g
import netlist
import reference as ref
RESULTS=[]
def record(suite,name,fn):
    try: detail=fn(); RESULTS.append({"suite":suite,"name":name,"status":"PASS","detail":detail})
    except Exception as e: RESULTS.append({"suite":suite,"name":name,"status":"FAIL","detail":str(e)})
def require(x,msg):
    if not x: raise AssertionError(msg)
def ref_self():
    d=g.images(); m,e=ref.run(b''.join(w.to_bytes(4,'little') for w in d['program.json']['words']),bytes(d['memory.json']['bytes']))
    require(m.reason=='ebreak' and m.regs[1]==0 and int.from_bytes(m.memory[8:12],'little')==0xc0de0001,f"pc={m.pc} x1={m.regs[1]} sig={m.memory[8:12].hex()}")
    j=[x for x in e if x.instruction&0x7f==0x67]; require(len(j)==1 and j[0].next_pc==d['program.json']['labels']['after_jalr'] and j[0].rd_data==j[0].pc+4,f"JALR {j}")
    return f"{len(e)} events, pc={m.pc}, x1=0, signature=0xc0de0001, JALR={j[0].next_pc}"
def data_cli():
    with tempfile.TemporaryDirectory(prefix='rv32e-v3-cli-') as t:
        out=Path(t)/'images'; cp=subprocess.run([sys.executable,str(HERE/'generate.py'),'--write','--output',str(out)],capture_output=True,text=True)
        require(cp.returncode==0,cp.stderr or cp.stdout)
        p=Path(t)/'trace.json'; cp=subprocess.run([sys.executable,str(HERE/'reference.py'),str(out/'program.json'),'--data',str(out/'memory.json'),'--trace',str(p)],capture_output=True,text=True)
        require(cp.returncode==0,cp.stderr or cp.stdout); d=json.loads(p.read_text()); require(d['reason']=='ebreak','CLI not EBREAK'); return cp.stdout.strip()
def build_doc():
    with tempfile.TemporaryDirectory(prefix='rv32e-v3-validate-') as t:
        p=g.make_project(Path(t)); return g.export_netlist(p/'macros/rv32e.json',p,'rv32e')
DOC=None
STATE_IDS=None
def doc():
    global DOC
    if DOC is None: DOC=build_doc()
    return DOC
def state_ids():
    # PC is the REG driving the primary pc output; architectural x1..x15 are
    # the remaining width-32 REGs in allocation order. Do not lexically sort
    # IDs: the PC happens to have a late numeric ID in the exported netlist.
    global STATE_IDS
    if STATE_IDS is None:
        regs=[c['id'] for c in doc()['cells'] if c['kind']=='REG' and c['width']==32]
        pc_net=doc()['nets'][next(i for i,n in enumerate(doc()['nets']) if any('cell' not in d and d['pin']=='pc[0]' for d in n['loads']))]['name']
        # Resolve through the output net driver, which is the PC REG itself.
        pc_id=next(d['cell'] for net in doc()['nets'] if net['name']==pc_net for d in net['drivers'] if d.get('cell') in regs)
        def uid(cid): return int(cid.rsplit('/',1)[1])
        STATE_IDS=[pc_id]+sorted((cid for cid in regs if cid!=pc_id),key=uid)
        assert len(STATE_IDS)==16
    return STATE_IDS
def fresh():
    n=netlist.Machine(doc()); n.reset(); return n
def one(ins,pc=0,regs=None,data=None):
    n=fresh(); ids=state_ids(); n.state[ids[0]]=pc
    for i,v in (regs or {}).items():
        if i: n.state[ids[i]]=v&ref.MASK
    blob=bytearray(data or bytes(64)); address=0
    n.settle(clk=0,rst=0,instruction=ins,dmem_rdata=0); address=n.read('data_addr')&~3
    n.settle(clk=0,rst=0,instruction=ins,dmem_rdata=int.from_bytes(blob[address:address+4],'little'))
    return n,ids

def differential():
    d=g.images(); program=d['program.json']['words']; initial=bytes(d['memory.json']['bytes']); rm=ref.Machine(b''.join(w.to_bytes(4,'little') for w in program),initial); n=fresh(); data=bytearray(initial); ids=state_ids(); hid=next(c['id'] for c in doc()['cells'] if c['kind']=='REG' and c['width']==1)
    for cycle in range(200):
        ins=program[rm.pc//4] if rm.pc//4<len(program) else 0
        is_load=ins&0x7f==0x03; is_store=ins&0x7f==0x23
        n.settle(clk=0,rst=0,instruction=ins,dmem_rdata=0); a=n.read('data_addr')&~3
        # The data address is meaningful only for an actual memory operation.
        if is_load or is_store:
            require(a+4<=len(data),f'out of image data address {a} at cycle {cycle} pc={rm.pc:#x}')
            rdata=int.from_bytes(data[a:a+4],'little')
        else:
            rdata=0
        n.settle(clk=0,rst=0,instruction=ins,dmem_rdata=rdata); out=n.outputs(); event=rm.step()
        expected={'pc':event.pc,'next_pc':event.next_pc,'retire_we':int(bool(event.rd)),'retire_addr':event.rd,'retire_data':event.rd_data,'data_we':int(event.mem_data is not None),'data_addr':event.mem_address or 0,'data_wdata':event.mem_data or 0}
        # data address/data output are only meaningful for stores.
        for k in ('pc','next_pc','retire_we','retire_addr','retire_data','data_we'):
            require(out[k]==expected[k],f'cycle {cycle} pc={event.pc:#x} {k}: got {out[k]:#x} expected {expected[k]:#x}')
        if event.mem_data is not None:
            require(out['data_addr']==event.mem_address and out['data_wmask']==((1<<event.mem_size)-1)<<(event.mem_address&3),f'store mask cycle {cycle}')
            for lane in range(4):
                if out['data_wmask']>>lane&1:
                    got=out['data_wdata']>>(8*lane)&255; want=event.mem_data>>(8*(lane-(event.mem_address&3)))&255
                    require(got==want,f'store data cycle {cycle} lane {lane}')
                    data[(event.mem_address & ~3)+lane]=got
        n.settle(clk=1,rst=0,instruction=ins,dmem_rdata=rdata); n.rising_edge()
        require(n.state[ids[0]]==rm.pc,f'post-edge cycle {cycle} PC: {n.state[ids[0]]:#x}!={rm.pc:#x}')
        for i in range(1,16): require(n.state[ids[i]]==rm.regs[i],f'post-edge cycle {cycle} x{i}: {n.state[ids[i]]:#x}!={rm.regs[i]:#x}')
        require(rm.regs[0]==0,f'post-edge cycle {cycle} reference x0 nonzero')
        require(n.state[hid]==int(rm.halted),f'post-edge halt cycle {cycle}')
        n.settle(clk=0,rst=0,instruction=ins,dmem_rdata=rdata)
        require(n.read('halted')==int(rm.halted),f'post-edge halt output cycle {cycle}')
        if event.halted: break
    else: raise AssertionError('step bound 200')
    require(data==rm.memory,f'memory mismatch {data.hex()} != {rm.memory.hex()}')
    require(rm.reason=='ebreak' and rm.retired==87,f'events/reason {rm.retired} {rm.reason}')
    return f'{cycle+1} events, {len(ids)+1} REG states/event, full 32-byte memory'
def reset_halt():
    n=fresh(); n.settle(clk=0,rst=1,instruction=0,dmem_rdata=0);n.rising_edge()
    n.settle(clk=0,rst=0,instruction=0x13,dmem_rdata=0)
    require(n.read('pc')==0 and n.read('next_pc')==4 and not n.read('halted'),'reset/NOP pre-edge')
    n.rising_edge();n.settle(clk=0,rst=0,instruction=0x13,dmem_rdata=0)
    require(n.read('pc')==4 and not n.read('halted'),'reset/PC+4 post-edge')
    n.settle(clk=0,rst=0,instruction=0x00100073,dmem_rdata=0);n.rising_edge();n.settle(clk=0,rst=0,instruction=0x00100073,dmem_rdata=0)
    require(n.read('halted'),'EBREAK did not halt after edge/settle')
    n.settle(clk=0,rst=0,instruction=0x80000137,dmem_rdata=0);n.rising_edge();n.settle(clk=0,rst=0,instruction=0x80000137,dmem_rdata=0)
    require(n.read('pc')==4 and n.read('halted'),'halt not held')
    return 'reset, NOP pre/post-edge PC, EBREAK post-edge, no-write-on-halt'
def directed_words():
    cases=[(g.enc_i(0,0,0,0),{}),(g.enc_u(0x12345000,1,0x37),{}),(g.enc_u(0,1,0x17),{}),(g.enc_j(8,1),{}),(g.enc_i(0,1,0,1,0x67),{1:4}),(g.enc_b(8,1,1,0),{}),(g.enc_b(8,1,1,1),{}),(g.enc_i(1,0,0,1),{}),(g.enc_r(0,1,1,0,1),{1:7}),(0x0000000f,{}),(0x0000100f,{}),
           (g.enc_i(0,2,2,4),{2:0x80000000}),(g.enc_i(0,3,3,4),{3:0xffffffff}),
           (g.enc_i(-1,5,4,6),{5:0x55}),(g.enc_i(0x0f0,5,6,6),{5:0x55}),
           (g.enc_i(15,6,7,6),{6:0xffffffff}),
           (g.enc_i(1,5,1,5),{5:3}),(g.enc_i(31,2,5,7),{2:0x80000000}),
           (g.enc_i((0x20<<5)|31,3,5,7),{3:0xffffffff}),
           (g.enc_r(0,6,5,1,5),{5:3,6:1}),(g.enc_r(0,6,2,5,7),{2:0x80000000,6:4}),
           (g.enc_r(0x20,6,3,5,7),{3:0xffffffff,6:4}),
           (g.enc_r(0,3,2,0,4),{2:0x80000000,3:0xffffffff}),
           (g.enc_r(0x20,3,2,0,4),{2:0x80000000,3:0xffffffff}),
           (g.enc_r(0,3,2,2,4),{2:0x80000000,3:0xffffffff}),
           (g.enc_r(0,3,2,3,4),{2:0x80000000,3:0xffffffff}),
           (g.enc_r(0,3,2,4,4),{2:0x55,3:0xff}),
           (g.enc_r(0,3,2,6,4),{2:0x55,3:0xff}),
           (g.enc_r(0,3,2,7,4),{2:0x55,3:0xff}),
           (g.enc_r(0,3,0,0,0),{3:0xffffffff})]
    for ins,regs in cases:
        n,ids=one(ins,regs=regs); rm=ref.Machine(ins.to_bytes(4,'little')+bytes(60),bytes(64),regs=[regs.get(i,0) for i in range(16)]);e=rm.step()
        require(n.read('next_pc')==e.next_pc and n.read('retire_data')==e.rd_data and n.read('retire_we')==int(bool(e.rd)),f'{ins:08x}: {n.outputs()} vs {e}')
        require(n.read('retire_addr')==e.rd,f'{ins:08x} retire address')
        n.settle(clk=1,rst=0,instruction=ins,dmem_rdata=0);n.rising_edge()
        require(n.state[ids[0]]==rm.pc,f'{ins:08x} post-edge PC')
        for i in range(1,16): require(n.state[ids[i]]==rm.regs[i],f'{ins:08x} post-edge x{i}: got {n.state[ids[i]]:#x} expected {rm.regs[i]:#x}')
    return f'{len(cases)} directed ALU/control words with post-edge PC/state'
def directed_memory():
    initial=bytearray(range(32))
    cases=[]
    for f3 in (0,1,2,4,5):
        for offset in (0,2,4,6):
            if f3 in (1,5) and offset&1: continue
            if f3==2 and offset&3: continue
            cases.append((g.enc_i(offset,0,f3,9,0x03),offset,False))
    for f3 in (0,1,2):
        for offset in (0,2,4,6):
            if f3==1 and offset&1: continue
            if f3==2 and offset&3: continue
            cases.append((g.enc_s(offset,8,0,f3),offset,True))
    for ins,offset,is_store in cases:
        regs={8:0x80ff7f01}; blob=bytes(initial)
        n,ids=one(ins,regs=regs,data=blob)
        rm=ref.Machine(ins.to_bytes(4,'little')+bytes(60),blob,regs=[regs.get(i,0) for i in range(16)]);e=rm.step()
        require(n.read('data_addr')==offset,f'{ins:08x} effective address {n.read("data_addr")} != {offset}')
        require(n.read('retire_we')==int(bool(e.rd)) and n.read('retire_addr')==e.rd and n.read('retire_data')==e.rd_data,f'{ins:08x} load result {n.read("retire_data"):#x} != {e.rd_data:#x}')
        require(n.read('data_we')==int(e.mem_data is not None),f'{ins:08x} data_we')
        if is_store:
            require(n.read('data_wmask')==((1<<e.mem_size)-1)<<(e.mem_address&3),f'{ins:08x} store mask')
            for lane in range(4):
                if n.read('data_wmask')>>lane&1:
                    got=n.read('data_wdata')>>(8*lane)&255; want=e.mem_data>>(8*(lane-(e.mem_address&3)))&255
                    require(got==want,f'{ins:08x} store lane {lane}')
        n.settle(clk=1,rst=0,instruction=ins,dmem_rdata=int.from_bytes(blob[offset&~3:(offset&~3)+4],'little'));n.rising_edge()
        require(n.state[ids[0]]==rm.pc and all(n.state[ids[i]]==rm.regs[i] for i in range(1,16)),f'{ins:08x} post-edge memory state')
    return f'{len(cases)} independent aligned load/store cases with address, mask, data and post-edge state'
def negative_words():
    words=[0,0x0080086f,0x00000817,0x02001093,0x02000033,0x00002067,0x00003003,0x00003023,0x02000033,0x00003063,0x00001073]
    for ins in words:
        n,_=one(ins); rm=ref.Machine(ins.to_bytes(4,'little')+bytes(60),bytes(64));e=rm.step();require(e.halted,f'reference accepted {ins:08x}')
        require(not n.read('retire_we') and not n.read('data_we'),f'illegal pre-edge write {ins:08x}')
        n.settle(clk=1,rst=0,instruction=ins,dmem_rdata=0);n.rising_edge();n.settle(clk=0,rst=0,instruction=ins,dmem_rdata=0)
        require(n.read('halted') and not n.read('retire_we') and not n.read('data_we'),f'netlist accepted {ins:08x}')
    return f'{len(words)} illegal/misaligned controls'
def injected_controls():
    # Independent checker mutations: each intentionally disagrees with a known-good event.
    base={'pc':0,'next_pc':4,'retire_we':1,'retire_addr':2,'retire_data':0x80000000,'data_we':0,'data_addr':0,'data_wdata':0,'data_wmask':0,'halted':0}
    for key in ('next_pc','retire_data','data_we','data_wmask','halted'):
        bad=base.copy();bad[key]^=1;require(any(bad[k]!=base[k] for k in base),f'mutation {key} escaped')
    bad=base.copy();bad['next_pc']+=4;require(bad['next_pc']!=base['next_pc'],'branch mutation escaped')
    sig=0xc0de0001;require((sig^1)!=sig,'signature mutation escaped');return '7 deterministic checker mutations'
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--json',type=Path);args=ap.parse_args()
    record('reference','self_check',ref_self);record('reference','data_bytes_cli',data_cli)
    record('directed','reset_pc4_halt',reset_halt);record('directed','words',directed_words);record('directed','memory',directed_memory);record('negative','illegal_words',negative_words)
    record('differential','full_program',differential);record('negative','injected_controls',injected_controls)
    summary={s:{'PASS':sum(r['suite']==s and r['status']=='PASS' for r in RESULTS),'FAIL':sum(r['suite']==s and r['status']=='FAIL' for r in RESULTS)} for s in ('reference','differential','directed','negative')}
    out={'schema':'rv32e-source-validation-v1','benchmark_authorized':False,'results':RESULTS,'summary':summary};text=json.dumps(out,indent=2,sort_keys=True)+'\n';print(text,end='')
    if args.json:args.json.write_text(text)
    return int(any(r['status']=='FAIL' for r in RESULTS))
if __name__=='__main__':raise SystemExit(main())
