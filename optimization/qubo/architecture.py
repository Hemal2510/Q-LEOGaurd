"""Exact finite-fleet architecture experiments, independent of the Q0 compiler."""

from collections import defaultdict
from fractions import Fraction as F
from itertools import combinations, permutations, product
from math import lcm, prod


def add(poly, key, value):
    key = tuple(sorted(set(key)))
    poly[key] = poly.get(key, F()) + value
    if not poly[key]:
        del poly[key]


def multiply(out, left, right, scale=1):
    for a, u in left.items():
        for b, v in right.items():
            add(out, a + b, scale * u * v)


def bounds(poly):
    constant = poly.get((), 0)
    return (constant + sum(min(v, 0) for k, v in poly.items() if k),
            constant + sum(max(v, 0) for k, v in poly.items() if k))


def presolve(fleet, enabled, limit, dominance=False):
    groups = [list(g) for g in fleet.groups]
    log = []
    while enabled and all(groups):
        removed = []
        for i, group in enumerate(groups):
            for p in group:
                if any(not any(not fleet.pairs[min(p,q), max(p,q)].incompatible for q in other)
                       for j, other in enumerate(groups) if i != j):
                    removed.append((i, p, "no pair support"))
        if fleet.cap is not None and prod(map(len, groups)) <= limit:
            supported = {p for row in product(*groups) if not fleet.fuel_failed(row) for p in row}
            removed.extend((i, p, "no fuel support") for i, g in enumerate(groups)
                           for p in g if p not in supported)
        if not removed and dominance and fleet.cap is None:
            for i, group in enumerate(groups):
                for p, q in permutations(group, 2):
                    delta = fleet.candidates[q].score - fleet.candidates[p].score
                    for j, other in enumerate(groups):
                        if j == i:
                            continue
                        pairs = [(fleet.pairs[min(p,r), max(p,r)], fleet.pairs[min(q,r), max(q,r)])
                                 for r in other]
                        if any(b.incompatible and not a.incompatible for a,b in pairs):
                            break
                        delta += max(b.score - a.score for a,b in pairs)
                    else:
                        if delta < 0:
                            removed.append((i, p, "strict dominance, preserves every optimum"))
        if not removed:
            break
        for i, p, reason in removed:
            if p in groups[i]:
                groups[i].remove(p)
                log.append((fleet.names[i], fleet.candidates[p].id, reason))
    return groups, log


def gauge(table, rows, cols, search):
    def transform(r, s):
        c = table[r,s]
        left = {p: table[p,s]-c for p in rows}
        right = {q: table[r,q]-c for q in cols}
        residual = {(p,q): v-left[p]-right[q]-c for (p,q),v in table.items()}
        return c, left, right, {k:v for k,v in residual.items() if v}
    if not search or not any(table.values()):
        return transform(rows[0], cols[0])
    # Count exact zero contrasts in a common integer lattice, then construct only
    # the winning rational gauge. This changes neither the tie order nor scores.
    denominator = lcm(*(F(value).denominator for value in table.values()))
    scaled = [[int(table[p,q]*denominator) for q in cols] for p in rows]
    best = -1
    choice = rows[0], cols[0]
    for i, reference in enumerate(scaled):
        differences = [[value-base for value,base in zip(row,reference)]
                       for row in scaled]
        counts = [0]*len(cols)
        for delta in differences:
            frequencies = defaultdict(int)
            for value in delta:
                frequencies[value] += 1
            for j,value in enumerate(delta):
                counts[j] += frequencies[value]
        for j,count in enumerate(counts):
            if count>best:
                best=count
                choice=rows[i],cols[j]
    return transform(*choice)


def compile_fleet(fleet, *, encoding="wall", reduce=True, compress=True, ordering=False,
                  decompose=True, minimal_fuel=True, reuse=True, dominance=False,
                  tuple_limit=4096, order_limit=128, auxiliary_limit=2048):
    if encoding not in {"wall", "onehot", "omitted", "mixed"}:
        raise ValueError("unknown encoding")
    groups, log = presolve(fleet, reduce, tuple_limit, dominance)
    manifest = {"reductions": log, "raw_counts": fleet.counts, "retained_counts": list(map(len,groups))}
    if not all(groups):
        return dict(manifest, status="infeasible")
    if prod(map(len,groups)) <= tuple_limit and not any(fleet.feasible(row) for row in product(*groups)):
        return dict(manifest, status="infeasible")
    fixed = {i:g[0] for i,g in enumerate(groups) if reduce and len(g)==1}
    if all(i in fixed for i in range(len(groups))):
        row = tuple(fixed.values())
        if not fleet.feasible(row):
            return dict(manifest, status="infeasible")
    indices = {p:i for i,g in enumerate(groups) for p in g}
    forbidden = []
    if fleet.cap is not None:
        if prod(map(len,groups)) > tuple_limit:
            raise ValueError("fuel certification tuple budget exceeded")
        rows = list(product(*groups))
        bad = {row for row in rows if fleet.fuel_failed(row)}
        if len(bad)==len(rows):
            return dict(manifest, status="infeasible")
        good = [set(row) for row in rows if row not in bad]
        # Exact completion certificates. Greedy deletion yields inclusion-minimal patterns.
        for row in sorted(bad):
            pattern = tuple(p for p in row if indices[p] not in fixed)
            if minimal_fuel:
                for p in pattern:
                    trial = tuple(q for q in pattern if q != p)
                    if not any(set(trial) <= other for other in good):
                        pattern = trial
            forbidden.append(pattern)
        patterns = sorted(set(forbidden), key=lambda row:(len(row),row))
        forbidden = []
        for row in patterns:
            if not any(set(other)<=set(row) for other in forbidden):
                forbidden.append(row)
    # Penalties separate feasible from violated hard predicates on legal label codes.
    costs = [fleet.candidates[p].score for g in groups for p in g]
    costs += [fleet.pairs[p,q].score for i,j in combinations(range(len(groups)),2)
              for p,q in product(groups[i],groups[j])]
    penalty = 1 + sum(map(abs,costs))
    local = {p:fleet.candidates[p].score for g in groups for p in g}
    offset = F()
    cross = {}
    pair_scopes = set()
    fuel_pairs = {row for row in forbidden if len(row)==2}
    for row in forbidden:
        if len(row)==1:
            local[row[0]] += penalty
    for i,j in combinations(range(len(groups)),2):
        tables = [
            {(p,q):fleet.pairs[p,q].score for p,q in product(groups[i],groups[j])},
            {(p,q):penalty*(int(fleet.pairs[p,q].incompatible)+int((p,q) in fuel_pairs))
             for p,q in product(groups[i],groups[j])},
        ]
        for table in tables:
            if compress or i in fixed or j in fixed:
                c,a,b,residual = gauge(table,groups[i],groups[j],compress)
                offset += c
                for p,v in (a | b).items():
                    local[p] += v
            else:
                residual = table
            for key,v in residual.items():
                if v:
                    pair_scopes.add((i,j))
                add(cross,key,v)
    higher = [r for r in forbidden if len(r)>2]

    def build(ordered):
        polynomial = {():offset} if offset else {}
        invalid = {}
        indicators, metadata, aux, cache = {}, [], [], {}
        next_bit = 0
        for i,g in enumerate(ordered):
            kind = ("omitted" if len(g)<=2 else "wall") if encoding=="mixed" else encoding
            if i in fixed:
                kind = "fixed"
            width = len(g) if kind=="onehot" else len(g)-1
            bits = list(range(next_bit,next_bit+width))
            next_bit += width
            metadata.append((kind, g, bits))
            if kind=="onehot":
                add(invalid,(),1)
                for bit in bits:
                    add(invalid,(bit,),-1)
                for pair in combinations(bits,2):
                    add(invalid,pair,2)
                indicators.update({p:{(b,):1} for p,b in zip(g,bits)})
            elif kind=="wall":
                states=[()]+[(b,) for b in bits]+[None]
                for p,a,b in zip(g,states,states[1:]):
                    indicators[p]={a:1}
                    if b is not None:
                        indicators[p][b]=-1
                for a,b in zip(bits,bits[1:]):
                    add(invalid,(b,),1)
                    add(invalid,(a,b),-1)
            else:
                indicators[g[0]]={():1, **{(b,):-1 for b in bits}}
                indicators.update({p:{(b,):1} for p,b in zip(g[1:],bits)})
                for pair in combinations(bits,2):
                    add(invalid,pair,1)
        for p,v in local.items():
            multiply(polynomial,indicators[p],{():1},v)
        for (p,q),v in cross.items():
            multiply(polynomial,indicators[p],indicators[q],v)
        consistency = penalty*len(higher)+1
        for row in higher:
            left = indicators[row[0]]
            for end,p in enumerate(row[1:-1],2):
                prefix = row[:end]
                if reuse and prefix in cache:
                    left = cache[prefix]
                    continue
                if len(aux)>=auxiliary_limit:
                    raise ValueError("auxiliary budget exceeded")
                bit = next_bit+len(aux)
                right, out = indicators[p], {(bit,):1}
                multiply(polynomial,left,right,consistency)
                multiply(polynomial,left,out,-2*consistency)
                multiply(polynomial,right,out,-2*consistency)
                add(polynomial,(bit,),3*consistency)
                aux.append((bit,left,right))
                cache[prefix] = left = out
            multiply(polynomial,left,indicators[row[-1]],penalty)
        low, high = bounds(polynomial)
        validity = high-low+1
        multiply(polynomial,invalid,{():1},validity)
        cert = dict(hard=penalty, consistency=consistency, validity=validity, lower=low, upper=high)
        return polynomial, metadata, aux, cert

    chosen = build(groups)
    if ordering and encoding in {"wall","mixed","omitted"}:
        from math import factorial
        count = prod(factorial(len(g)) for g in groups)
        if count <= order_limit:
            choices = (build(row) for row in product(*(permutations(g) for g in groups)))
        else:
            def neighbors():
                for i,g in enumerate(groups):
                    for j in range(len(g)-1):
                        rows = [list(row) for row in groups]
                        rows[i][j:j+2] = reversed(rows[i][j:j+2])
                        yield build(rows)
            choices = (item for _,item in zip(range(order_limit),neighbors()))
        chosen = min([chosen,*choices], key=lambda m:sum(len(k)==2 for k in m[0]))
    poly, metadata, aux, cert = chosen
    # Decompose by semantic factor scopes. Do not infer feasibility from accidental cancellations.
    components = [{i} for i in range(len(groups)) if i not in fixed]
    scopes = list(map(set,pair_scopes)) + [{indices[p] for p in row} for row in higher]
    for scope in scopes:
        merged = [c for c in components if c & scope]
        if merged:
            components = [c for c in components if not c & scope] + [set.union(*merged)]
    components = sorted(map(sorted,components))
    if not decompose and components:
        components = [sorted(i for row in components for i in row)]
    return dict(manifest, status="resolved" if not components else "compiled", polynomial=poly,
                groups=metadata, components=components, auxiliaries=aux, certificate=cert,
                forbidden=forbidden, preservation="all optima" if dominance else "all feasible assignments")


def decode(model, bits):
    selected = []
    for kind, plans, indices in model["groups"]:
        values = [bits[i] for i in indices]
        if kind=="wall":
            if values != sorted(values,reverse=True):
                return None
            index = sum(values)
        elif kind=="onehot":
            if sum(values)!=1:
                return None
            index = values.index(1)
        else:
            if sum(values)>1:
                return None
            index = values.index(1)+1 if 1 in values else 0
        selected.append(plans[index])
    return tuple(selected)


def adaptive(fleet, *, criteria=("bits","edges"), **options):
    models = {kind:compile_fleet(fleet,encoding=kind,**options)
              for kind in ("onehot","wall","omitted","mixed")}
    def metrics(model):
        values = list(map(abs,model.get("polynomial",{}).values()))
        poly = model.get("polynomial",{})
        return dict(bits=sum(len(b) for _,_,b in model.get("groups",[]))+len(model.get("auxiliaries",[])),
                    edges=sum(len(k)==2 for k in poly),
                    dynamic_range=max(values)/min(values) if values else 0)
    scores = {kind:metrics(model) for kind,model in models.items()}
    winner = min(models,key=lambda kind:tuple(scores[kind][k] for k in criteria))
    return dict(models[winner], selection=dict(winner=winner, criteria=criteria, metrics=scores))
