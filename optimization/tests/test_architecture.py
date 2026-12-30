from fractions import Fraction as F
from itertools import product
import json
from dataclasses import replace
from pathlib import Path

import pytest

from qubo.architecture import adaptive, compile_fleet, decode
from qubo.instance import parse_instance, read_json
from qubo.interchange import dumps
from qubo.ising import ising_energy
from qubo.study import export, synthetic


def verify(fleet, model):
    expected = {row:fleet.score(row) for row in product(*fleet.groups) if fleet.feasible(row)}
    assert (model["status"]=="infeasible")== (not expected)
    if not expected:
        return
    doc = json.loads(dumps(export(fleet,model,{})))
    encoded = doc["ising"]
    ising = (F(encoded["offset"]),list(map(F,encoded["z"])),{(i,j):F(v) for i,j,v in encoded["zz"]})
    n = len(ising[1])
    minima = {}
    for bits in product((0,1),repeat=n):
        energy = sum(v for k,v in model["polynomial"].items() if all(bits[i] for i in k))
        matrix = doc["matrix"]
        assert energy == F(matrix["offset"])+sum(F(v) for i,j,v in matrix["entries"] if bits[i] and bits[j])
        assert energy == ising_energy(ising,bits)
        row = decode(model,bits)
        if row not in expected:
            assert energy > min(expected.values())
        else:
            consistent = all(bits[z]==sum(v for k,v in left.items() if all(bits[i] for i in k))
                                    *sum(v for k,v in right.items() if all(bits[i] for i in k))
                             for z,left,right in model["auxiliaries"])
            assert energy == expected[row] if consistent else energy > expected[row]
            minima[row] = min(energy,minima.get(row,energy))
    assert minima == expected


def load(name):
    return parse_instance(read_json(Path(__file__).resolve().parents[1]/f"example-{name}.json"))


@pytest.mark.parametrize("encoding",["onehot","wall","omitted","mixed"])
@pytest.mark.parametrize("name",["finite-fleet","shared-fuel-fleet","coordinated-multievent"])
def test_frozen(name,encoding):
    fleet=load(name)
    verify(fleet,compile_fleet(fleet,encoding=encoding))


def test_architecture_counts():
    fleet=load("shared-fuel-fleet")
    for reorder, edges in ((False,6),(True,4)):
        model=compile_fleet(fleet,ordering=reorder,reduce=False)
        assert sum(len(k)==2 for k in model["polynomial"])==edges
        verify(fleet,model)
    assert len(compile_fleet(load("finite-fleet"))["components"])==2
    assert compile_fleet(load("coordinated-multievent"))["status"]=="resolved"


@pytest.mark.parametrize("seed",range(8))
def test_fuel_and_random(seed):
    fleet=synthetic(3,2,"chain" if seed%2 else "independent",F(1,2),seed)
    verify(fleet,adaptive(fleet,reduce=False,minimal_fuel=bool(seed%2),reuse=bool(seed%3)))


def test_binary64_boundary():
    fleet=synthetic(2,2,"independent",F(3,10))
    candidates=tuple(replace(c,fuel=v) for c,v in zip(fleet.candidates,(F(),F(1,10),F(),F(1,5))))
    fleet=replace(fleet,candidates=candidates)
    model=compile_fleet(fleet)
    assert model["forbidden"]==[(1,3)]
    verify(fleet,model)


def test_infeasible_and_ties():
    fleet=synthetic(2,2,"independent",F())
    tied=replace(fleet,candidates=tuple(replace(c,score=F()) for c in fleet.candidates),cap=None)
    verify(tied,compile_fleet(tied))
    impossible=replace(fleet,candidates=tuple(replace(c,fuel=F(1)) for c in fleet.candidates))
    verify(impossible,compile_fleet(impossible))
