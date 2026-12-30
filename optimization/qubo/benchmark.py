"""Reproducible finite-plan compiler campaign. Run from optimization/."""

import argparse
from collections import Counter
import csv
from fractions import Fraction as F
from itertools import combinations, product
import json
from math import exp, prod
import os
from pathlib import Path
import platform
from random import Random
from statistics import mean, median, pstdev, quantiles
import subprocess
from time import perf_counter
import tracemalloc

from .architecture import adaptive, compile_fleet, decode
from .formulation import formulate
from .instance import parse_instance, read_json
from .interchange import dumps
from .ising import ising_energy, to_ising
from .study import export, synthetic


VARIANTS = {
    "presolve": dict(encoding="onehot", compress=False, decompose=False, minimal_fuel=False, reuse=False),
    "gauge": dict(encoding="onehot", reduce=False, decompose=False, minimal_fuel=False, reuse=False),
    "decompose": dict(encoding="onehot", compress=False, reduce=False, minimal_fuel=False, reuse=False),
    "wall": dict(encoding="wall", reduce=False, compress=False, decompose=False, minimal_fuel=False, reuse=False),
    "ordered": dict(encoding="wall", reduce=False, ordering=True, minimal_fuel=False, reuse=False),
    "omitted": dict(encoding="omitted"),
    "mixed": dict(encoding="mixed"),
    "fuel": dict(encoding="onehot", compress=False, reduce=False, decompose=False),
}


def oracle(fleet, limit=4096):
    if prod(map(len,fleet.groups))>limit:
        return None
    result={}
    for row in product(*fleet.groups):
        edges=[fleet.pairs[p,q] for p,q in combinations(row,2)]
        if any(edge.incompatible for edge in edges):
            continue
        if fleet.cap is not None and sum(float(fleet.candidates[p].fuel) for p in row)>float(fleet.cap):
            continue
        result[row]=sum(fleet.candidates[p].score for p in row)+sum(edge.score for edge in edges)
    return result


def eliminate(groups, factors, limit=30_000):
    """Exact min-sum elimination with a bounded intermediate table."""
    factors=list(factors)
    for i in range(len(groups)):
        bucket=[item for item in factors if i in item[0]]
        factors=[item for item in factors if i not in item[0]]
        scope=sorted({j for keys,_ in bucket for j in keys}-{i})
        if prod(len(groups[j]) for j in [i,*scope])>limit:
            raise ValueError("exact elimination bucket budget")
        result={}
        for suffix in product(*(groups[j] for j in scope)):
            assignment=dict(zip(scope,suffix))
            values=[]
            for p in groups[i]:
                assignment[i]=p
                items=[table.get(tuple(assignment[j] for j in keys)) for keys,table in bucket]
                if all(v is not None for v in items):
                    values.append(sum(items))
            if values:
                result[suffix]=min(values)
        factors.append((scope,result))
    return sum(table[()] for _,table in factors) if all(() in table for _,table in factors) else None


def large_oracle(fleet, compiled):
    _,_,offset,q,model,doc=compiled
    if fleet.cap is not None or doc is None or model["auxiliaries"]:
        raise ValueError("large oracle requires uncapped architecture without auxiliaries")
    groups=fleet.groups
    original=[([i],{(p,):fleet.candidates[p].score for p in g}) for i,g in enumerate(groups)]
    for i,j in combinations(range(len(groups)),2):
        table={(p,r):fleet.pairs[p,r] for p,r in product(groups[i],groups[j])}
        if any(v.score or v.incompatible for v in table.values()):
            original.append(([i,j],{k:v.score for k,v in table.items() if not v.incompatible}))
    expected=eliminate(groups,original)
    reduced=[g for _,g,_ in model["groups"]]
    indicators={}
    owners={}
    for i,(kind,group,bits) in enumerate(model["groups"]):
        for k,b in enumerate(bits):
            owners[b]=i
            indicators[b]={p:int(j==k if kind=="onehot" else j>k if kind=="wall" else j==k+1)
                           for j,p in enumerate(group)}
    tables={}
    for (a,b),v in q.items():
        scope=tuple(sorted({owners[a],owners[b]}))
        table=tables.setdefault(scope,{row:F() for row in product(*(reduced[i] for i in scope))})
        for row in table:
            labels=dict(zip(scope,row))
            table[row]+=v*indicators[a][labels[owners[a]]]*indicators[b][labels[owners[b]]]
    observed=eliminate(reduced,tables.items())
    if expected is None:
        raise ValueError("large original infeasible, no feasible incumbent for comparison")
    assert observed+offset==expected
    return expected


def compile_case(fleet, name):
    if name=="Q0":
        model=formulate(fleet,tuple_limit=4096)
        return (model.status, model.size, model.offset, model.coefficients, model, None)
    model=adaptive(fleet,ordering=True) if name=="adaptive" else compile_fleet(fleet,**VARIANTS[name])
    if model["status"]=="infeasible":
        return ("infeasible",0,F(),{},model,None)
    doc=export(fleet,model,{})
    q={(i,j):v for i,j,v in doc["matrix"]["entries"]}
    return (model["status"],doc["resources"]["total"],doc["matrix"]["offset"],q,model,doc)


def energy(bits, offset, q):
    return offset+sum(v for (i,j),v in q.items() if bits[i] and bits[j])


def label(fleet, name, model, bits):
    if name!="Q0":
        return decode(model,bits)
    groups=[tuple(i for i in group if bits[i]) for group in fleet.groups]
    return tuple(g[0] for g in groups) if all(len(g)==1 for g in groups) else None


def consistent(name, model, bits):
    if name=="Q0":
        return all(bits[z]==bits[a]*bits[b] for z,a,b in model.auxiliaries)
    def value(poly):
        return sum(v for k,v in poly.items() if all(bits[i] for i in k))
    return all(bits[z]==value(a)*value(b) for z,a,b in model["auxiliaries"])


def assess(fleet, name, compiled, known, bit_limit):
    status,n,offset,q,model,_=compiled
    if known is None:
        return {"validation":"oracle budget"}
    if status=="infeasible":
        assert not known
        return {"validation":"infeasible certified","states":0}
    if n>bit_limit:
        return {"validation":"binary enumeration budget"}
    ising=to_ising(offset,q,n)
    best=min(known.values()) if known else None
    feasible=set()
    invalid=None
    for bits in product((0,1),repeat=n):
        value=energy(bits,offset,q)
        assert value==ising_energy(ising,bits)
        row=label(fleet,name,model,bits)
        if row in known and consistent(name,model,bits):
            assert value==known[row]
            feasible.add(row)
        else:
            invalid=value if invalid is None else min(value,invalid)
            if best is not None:
                assert value>best
            if row in known:
                assert value>known[row]
    assert feasible==set(known)
    return {"validation":"exhaustive","states":2**n,"optimum":best,
            "optima":[[fleet.candidates[i].id for i in row] for row in known if known[row]==best],
            "invalid_gap":invalid-best if invalid is not None and best is not None else None}


def precision(fleet,name,compiled,known):
    _,n,offset,q,model,_=compiled
    spins=list(product((0,1),repeat=n))
    optimum=min(known.values())
    reference={row for row,value in known.items() if value==optimum}
    scale=max(map(abs,q.values()),default=F(1))
    results=[]
    for width in (8,12,16,24,32,40,48,53):
        step=scale/(2**(width-1)-1)
        rounded={k:round(v/step) for k,v in q.items()}
        values=[energy(bits,0,rounded) for bits in spins]
        minimum=min(values)
        decoded=[]
        by_score={}
        for bits,value in zip(spins,values):
            row=label(fleet,name,model,bits)
            if row in known and consistent(name,model,bits):
                by_score.setdefault(known[row],set()).add(value)
            if value==minimum:
                decoded.append(row if row in known and consistent(name,model,bits) else None)
        valid=[known[row] for row in decoded if row is not None]
        levels=[by_score[s] for s in sorted(by_score)]
        invalid=[value for bits,value in zip(spins,values)
                 if label(fleet,name,model,bits) not in known or not consistent(name,model,bits)]
        results.append(dict(width=width,step=step,optimal_set_preserved=set(decoded)==reference,
                            invalid_minimizers=decoded.count(None),minimizers=len(decoded),
                            best_original_gap=min(valid)-optimum if valid else None,
                            strict_order_preserved=all(max(a)<min(b) for a,b in zip(levels,levels[1:])),
                            exact_ties_preserved=all(len(v)==1 for v in levels),
                            invalid_gap=(min(invalid)-minimum)*step if invalid else None))
    return results


def heuristic(fleet,name,compiled,known,seed,steps,method):
    _,n,offset,q,model,_=compiled
    rng=Random(seed)
    bits=[rng.randrange(2) for _ in range(n)]
    scale=float(max(map(abs,q.values()),default=1))
    recent={}
    samples=valid=hits=0
    best=None
    optimum=min(known.values()) if known else None
    start=perf_counter()
    for sweep in range(steps):
        moves=[]
        for i in range(n) if method=="tabu" else [rng.randrange(n)]:
            delta=(1-2*bits[i])*sum(v*(bits[b if a==i else a] if a!=b else 1)
                                     for (a,b),v in q.items() if i in (a,b))
            if method!="tabu" or recent.get(i,-1)<=sweep:
                moves.append((delta,i))
        if moves:
            delta,i=min(moves)
            temperature=scale*(.01+.99*(1-sweep/steps))
            if method=="tabu" or delta<=0 or rng.random()<exp(-float(delta)/temperature):
                bits[i]^=1
                recent[i]=sweep+min(5,n-1)
        row=label(fleet,name,model,bits)
        samples+=1
        if row in known and consistent(name,model,bits):
            value=known[row]
            valid+=1
            hits+=value==optimum
            best=value if best is None else min(best,value)
    return dict(method=method,seed=seed,seconds=perf_counter()-start,steps=steps,
                feasible_rate=valid/samples,optimal_rate=hits/samples,
                best=best,gap=best-optimum if best is not None else None)


def circuits(n,q):
    zz=sum(i!=j for i,j in q)
    _,z,_=to_ising(F(),q,n)
    logical=[dict(p=p,x_rotations=p*n,z_rotations=p*sum(map(bool,z)),zz_rotations=p*zz)
             for p in (1,2,3)]
    try:
        from qiskit import QuantumCircuit, transpile
        from qiskit.transpiler import CouplingMap
    except ImportError:
        return {"logical":logical,"transpilation":"unsupported: Qiskit unavailable"}
    if not n or n>16:
        return {"logical":logical,"transpilation":"qubit budget or zero-qubit result"}
    measurements=[]
    for p in (1,2,3):
        circuit=QuantumCircuit(n)
        circuit.h(range(n))
        for _ in range(p):
            for i,h in enumerate(z):
                if h:
                    circuit.rz(.3,i)
            for i,j in q:
                if i!=j:
                    circuit.rzz(.4,i,j)
            circuit.rx(.2,range(n))
        for topology in ("all-to-all","line"):
            start=perf_counter()
            out=transpile(circuit,basis_gates=["rx","rz","cx"],
                          coupling_map=CouplingMap.from_line(n) if topology=="line" else None,
                          optimization_level=1,seed_transpiler=17)
            measurements.append(dict(p=p,topology=topology,qubits=out.num_qubits,depth=out.depth(),
                                     two_qubit_depth=out.depth(lambda inst:len(inst.qubits)==2),
                                     gates=dict(out.count_ops()),seconds=perf_counter()-start))
    return {"logical":logical,"transpilation":measurements}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("smoke","standard","extended"),default="standard")
    parser.add_argument("--seeds",nargs="+",type=int,default=[17,41])
    parser.add_argument("--repeats",type=int,default=3)
    parser.add_argument("--bit-limit",type=int,default=12)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    checkpoint=args.output/"rows.jsonl"
    done=set()
    if checkpoint.exists():
        done={row["key"] for row in map(json.loads,checkpoint.read_text().splitlines())}
    cases=[(p.stem,lambda p=p:parse_instance(read_json(p))) for p in sorted(Path(".").glob("example-*.json"))]
    shapes=[(2,2,"independent"),(4,3,"chain"),(8,5,"clusters"),(8,5,"bridged"),(16,9,"dense")]
    if args.mode!="smoke":
        cases.extend((f"algebraic-v1-{m}-{n}-{g}-{s}",lambda m=m,n=n,g=g,s=s:synthetic(m,n,g,seed=s))
                     for m,n,g in shapes for s in args.seeds)
    if args.mode=="extended":
        cases.extend((f"fuel-v1-{m}-{n}-{s}-{cap}",lambda m=m,n=n,s=s,cap=cap:synthetic(m,n,"chain",cap,s))
                     for m,n in [(3,2),(4,3),(8,5)] for s in args.seeds for cap in (F(1,2),F(100)))
    revision=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    for identifier,load in cases:
        start=perf_counter()
        fleet=load()
        load_time=perf_counter()-start
        known=oracle(fleet)
        for name in ["Q0",*VARIANTS,"adaptive"]:
            key=f"{revision}:{args.mode}:{args.repeats}:{args.bit_limit}:{args.seeds}:{identifier}:{name}"
            if key in done:
                continue
            row=dict(key=key,instance=identifier,variant=name,revision=revision,load_seconds=load_time,
                     spacecraft=len(fleet.groups),raw=sum(fleet.counts))
            try:
                if name in ("ordered","adaptive") and sum(map(len,fleet.groups))>60:
                    raise ValueError("ordering campaign limited to 60 retained candidates")
                compiled=compile_case(fleet,name)
                times=[]
                for _ in range(args.repeats):
                    start=perf_counter()
                    compile_case(fleet,name)
                    times.append(perf_counter()-start)
                tracemalloc.start()
                compile_case(fleet,name)
                _,peak=tracemalloc.get_traced_memory()
                tracemalloc.stop()
                status,n,offset,q,model,doc=compiled
                row.update(status=status,bits=n,zz=sum(i!=j for i,j in q),peak_python_bytes=peak,
                           median_seconds=median(times),mean_seconds=mean(times),sd_seconds=pstdev(times),
                           p90_seconds=quantiles(times,n=10,method="inclusive")[-1] if len(times)>1 else times[0],
                           samples_seconds=times)
                if doc:
                    row.update(doc["resources"],components=len(doc["components"]))
                row.update(assess(fleet,name,compiled,known,args.bit_limit))
                if known is None and doc and fleet.cap is None:
                    try:
                        row.update(optimum=large_oracle(fleet,compiled),validation="exact min-sum elimination")
                    except ValueError as error:
                        row.update(validation=str(error))
                if known and 0<n<=args.bit_limit and name in ("Q0","adaptive"):
                    row["precision"]=precision(fleet,name,compiled,known)
                    row["heuristics"]=[heuristic(fleet,name,compiled,known,seed,250,method)
                                       for seed in args.seeds for method in ("anneal","tabu")]
                if status!="infeasible" and name in ("Q0","adaptive"):
                    row["circuits"]=circuits(n,q)
            except (ValueError,AssertionError) as error:
                row.update(status="validation_failure" if isinstance(error,AssertionError) else "unsupported",
                           reason=str(error) or "exact acceptance assertion failed")
            with checkpoint.open("a",encoding="utf-8") as stream:
                stream.write(json.dumps(json.loads(dumps(row)),separators=(",",":"))+"\n")
            print(identifier,name,row["status"],flush=True)
    rows=[json.loads(line) for line in checkpoint.read_text().splitlines()]
    fields=sorted({key for row in rows for key,val in row.items() if not isinstance(val,(dict,list))})
    with (args.output/"summary.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fields,extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    (args.output/"environment.json").write_text(dumps(dict(
        revision=revision,python=platform.python_version(),system=platform.platform(),
        processor=os.environ.get("PROCESSOR_IDENTIFIER",platform.processor()),
        logical_processors=os.cpu_count(),seeds=args.seeds,mode=args.mode,repeats=args.repeats,
        bit_limit=args.bit_limit,status_counts=Counter(row["status"] for row in rows))),encoding="utf-8")


if __name__=="__main__":
    main()
