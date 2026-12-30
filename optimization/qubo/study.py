"""Export and measure exact architecture variants without changing Q0."""

import argparse
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
from random import Random
from time import perf_counter
from itertools import combinations

from .architecture import adaptive, compile_fleet
from .instance import BASELINE_COMMIT, Candidate, Fleet, Pair, parse_instance, parse_json
from .interchange import dumps
from .ising import to_ising


def synthetic(craft, plans, graph, cap=None, seed=17):
    """Version-1 algebraic benchmark family with signed rational pair scores."""
    rng = Random(seed)
    names = tuple(f"S{i}" for i in range(craft))
    groups = tuple(tuple(range(i*plans,(i+1)*plans)) for i in range(craft))
    candidates = tuple(Candidate(name,j,F(rng.randrange(9)),F(j,4),j==0)
                       for name in names for j in range(plans))
    def edge(i,j):
        return (graph=="dense" or graph=="chain" and j==i+1
                or graph in {"clusters","bridged"} and (i//4==j//4 or graph=="bridged" and j==i+1))
    pairs = {(p,q):Pair(F(rng.randrange(-4,5)) if edge(i,j) else F(),
                        edge(i,j) and p%plans==q%plans==plans-1)
             for i,j in combinations(range(craft),2) for p in groups[i] for q in groups[j]}
    return Fleet(names,groups,candidates,pairs,cap,(plans,)*craft,{},None,2)


def export(fleet, model, provenance):
    result = {k:v for k,v in model.items() if k not in {"polynomial","groups","auxiliaries"}}
    result.update(schema="q-leoguard.architecture",schema_version=1,source=provenance,
                  energy_scale=1,coefficient_format="exact rational",
                  objective_configuration=fleet.objectives,
                  endianness="index zero is rightmost in standard single-register counts")
    if model["status"]=="infeasible":
        return result
    groups, aux = model["groups"], model["auxiliaries"]
    poly = model["polynomial"]
    q = {(k[0],k[-1]):v for k,v in poly.items() if k}
    offset = poly.get((),F())
    size = sum(len(bits) for _,_,bits in groups)+len(aux)
    constant,z,zz = to_ising(offset,q,size)
    owners = {bit:c for c,component in enumerate(model["components"])
              for i in component for bit in groups[i][2]}
    for bit,left,right in aux:
        owners[bit] = next(owners[k[0]] for k in left.keys()|right.keys() if k)
    values = list(map(abs,q.values()))
    component_bits = [[bit for bit in range(size) if owners[bit]==i]
                      for i in range(len(model["components"]))]
    blocks = []
    for bits in component_bits:
        index = {bit:i for i,bit in enumerate(bits)}
        entries = [(index[i],index[j],v) for (i,j),v in sorted(q.items()) if i in index]
        blocks.append({"global_bits":bits,"dimensions":[len(bits),len(bits)],"entries":entries})
    def cast_error(values):
        try:
            return sum((abs(v-F(float(v))) for v in values),F())
        except (OverflowError,ValueError):
            return None
    original = [abs(c.score) for c in fleet.candidates]+[abs(p.score) for p in fleet.pairs.values()]
    peak = max(original,default=0)
    result.update(
        groups=[dict(spacecraft=name, encoding=kind,bits=bits,
                     plans=[fleet.candidates[p].id for p in labels])
                for name,(kind,labels,bits) in zip(fleet.names,groups,strict=True)],
        forbidden_fuel=[[dict(spacecraft=fleet.candidates[p].spacecraft,
                              plan=fleet.candidates[p].id) for p in row] for row in model["forbidden"]],
        auxiliaries=[dict(bit=b,left=list(a.items()),right=list(c.items())) for b,a,c in aux],
        matrix=dict(dimensions=[size,size],offset=offset,entries=[(*k,v) for k,v in sorted(q.items())]),
        ising=dict(offset=constant,z=z,zz=[(*k,v) for k,v in sorted(zz.items())]),
        component_bits=component_bits, component_matrices=blocks,
        resources=dict(decision=size-len(aux),auxiliary=len(aux),total=size,
                       largest_component=max((list(owners.values()).count(i) for i in set(owners.values())),default=0),
                       linear=len(q)-len(zz),quadratic=len(zz),z=sum(bool(v) for v in z),zz=len(zz),
                       density=F(2*len(q),size*(size+1)) if size else 0,
                       dynamic_range=max(values)/min(values) if values else 0,
                       hard_to_objective=model["certificate"]["hard"]/peak if peak else None,
                       qubo_cast_bound=cast_error([offset,*q.values()]),
                       ising_cast_bound=cast_error([constant,*z,*zz.values()])),
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance",type=Path,nargs="?")
    parser.add_argument("--synthetic",nargs=3,metavar=("CRAFT","PLANS","GRAPH"))
    parser.add_argument("--encoding",choices=("onehot","wall","omitted","mixed","adaptive"),default="adaptive")
    parser.add_argument("--order",action="store_true")
    parser.add_argument("--no-reduce",action="store_true")
    parser.add_argument("--no-compress",action="store_true")
    parser.add_argument("--no-decompose",action="store_true")
    parser.add_argument("--full-fuel",action="store_true")
    parser.add_argument("--no-reuse",action="store_true")
    parser.add_argument("--dominance",action="store_true")
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    try:
        if args.synthetic:
            m,n,g=args.synthetic
            fleet=synthetic(int(m),int(n),g)
            source={"id":f"synthetic-v1-{m}-{n}-{g}-17"}
        elif args.instance:
            source_text=args.instance.read_text(encoding="utf-8")
            fleet=parse_instance(parse_json(source_text))
            source={"id":args.instance.stem,"baseline":BASELINE_COMMIT,
                    "sha256_utf8_lf":sha256(source_text.encode()).hexdigest()}
        else:
            parser.error("provide an input instance or synthetic dimensions")
        options=dict(ordering=args.order,reduce=not args.no_reduce,compress=not args.no_compress,
                     decompose=not args.no_decompose,minimal_fuel=not args.full_fuel,
                     reuse=not args.no_reuse,dominance=args.dominance)
        start=perf_counter()
        model=adaptive(fleet,**options) if args.encoding=="adaptive" else compile_fleet(fleet,encoding=args.encoding,**options)
        elapsed=perf_counter()-start
        document=export(fleet,model,source)
        if args.output:
            args.output.write_text(dumps(document),encoding="utf-8")
        else:
            print(dumps(document),end="")
        import sys
        print(f"compile_seconds={elapsed:.6f}",file=sys.stderr)
    except (OSError,ValueError) as error:
        parser.error(str(error))


if __name__=="__main__":
    main()
