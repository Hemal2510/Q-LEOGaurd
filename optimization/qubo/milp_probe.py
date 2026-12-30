"""Bounded HiGHS probe for uncapped synthetic fleets."""

from itertools import combinations
from math import inf
from time import perf_counter

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix


def solve(fleet, seconds=3):
    if fleet.cap is not None:
        raise ValueError("MILP probe does not substitute for the frozen fuel predicate")
    costs=[c.score for c in fleet.candidates]
    rows, cols, vals, lower, upper = [], [], [], [], []
    def constraint(coefficients, lo, hi):
        i=len(lower)
        for j,v in coefficients.items():
            rows.append(i)
            cols.append(j)
            vals.append(v)
        lower.append(lo)
        upper.append(hi)
    for group in fleet.groups:
        constraint({p:1 for p in group},1,1)
    for (a,b),pair in fleet.pairs.items():
        if pair.incompatible:
            constraint({a:1,b:1},-inf,1)
        elif pair.score:
            z=len(costs)
            costs.append(pair.score)
            constraint({z:1,a:-1},-inf,0)
            constraint({z:1,b:-1},-inf,0)
            constraint({z:1,a:-1,b:-1},-1,inf)
    matrix=coo_matrix((vals,(rows,cols)),shape=(len(lower),len(costs))).tocsc()
    start=perf_counter()
    out=milp(np.array(costs,dtype=float),integrality=np.ones(len(costs)),
             bounds=Bounds(0,1),constraints=LinearConstraint(matrix,lower,upper),
             options={"time_limit":seconds,"mip_rel_gap":0})
    row=None
    if out.x is not None:
        groups=[tuple(p for p in g if out.x[p]>.5) for g in fleet.groups]
        if all(len(g)==1 for g in groups):
            candidate=tuple(g[0] for g in groups)
            if fleet.feasible(candidate):
                row=candidate
    bound=sum(min(fleet.candidates[p].score for p in g) for g in fleet.groups)
    for a,b in combinations(fleet.groups,2):
        scores=[fleet.pairs[p,q].score for p in a for q in b if not fleet.pairs[p,q].incompatible]
        if not scores:
            return {"status":"exact infeasibility by empty pair support"}
        bound+=min(scores)
    return dict(status=out.status,solver_message=out.message,seconds=perf_counter()-start,
                mip_dual_bound=getattr(out,"mip_dual_bound",None),exact_factor_lower_bound=bound,
                witness=None if row is None else [fleet.candidates[p].id for p in row],
                exact_witness_score=None if row is None else fleet.score(row))
