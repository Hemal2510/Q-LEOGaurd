from fractions import Fraction
from random import Random

from qubo.architecture import gauge
from qubo.benchmark import compile_case, large_oracle, oracle
from qubo.study import synthetic


def test_fast_gauge_matches_exhaustive_reference_choice():
    rng=Random(18)
    for _ in range(30):
        a,b=range(4),range(5)
        values={(i,j):Fraction(rng.randrange(-3,4),rng.randrange(1,7)) for i in a for j in b}
        def reference(i,j):
            return sum(v-values[p,j]-values[i,q]+values[i,j]!=0 for (p,q),v in values.items())
        r,s=min(values,key=lambda pair:reference(*pair))
        c,left,right,residual=gauge(values,a,b,True)
        assert c==values[r,s]
        assert left=={i:values[i,s]-c for i in a}
        assert right=={j:values[r,j]-c for j in b}
        assert all(c+left[i]+right[j]+residual.get((i,j),0)==v for (i,j),v in values.items())


def test_independent_elimination_matches_small_enumerator():
    fleet=synthetic(4,3,"chain")
    assert large_oracle(fleet,compile_case(fleet,"ordered"))==min(oracle(fleet).values())
