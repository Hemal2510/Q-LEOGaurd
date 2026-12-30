# Q-LEO Guard QUBO implementation report

**Acceptance gate passed for the frozen finite-plan synthetic model.** The implementation is in the isolated `D:/Q-LEOGaurd/qubo-formulation` checkout on branch `qubo-formulation`. The compiler, tests, and interface were introduced in `816785884f621ee6396e872f84d42b391c187db0`, based on the frozen classical commit `912a2384675d3c0ba8df8c3586b9123d230d3045`. The original checkout and the orbital-platform worktree were left intact.

## Architecture and model boundary

- [instance.py](instance.py) ingests schema versions 1 and 2, checks local and controlled-pair feasibility evidence, and preserves exported scores and candidate identities.
- [formulation.py](formulation.py) builds the exact upper-triangular polynomial and contribution ledger, constructs its penalty certificate, and encodes and decodes assignments.
- [interchange.py](interchange.py) serializes rational coefficients, preserves offsets, verifies reconstruction, and reports resources and coefficient-cast errors.
- [ising.py](ising.py) is the independent basis-energy conversion. [validation.py](validation.py) compares direct gate evaluation, the reconstructed QUBO, the Ising Hamiltonian, and the classical product for small inputs.
- [INTERFACE.md](INTERFACE.md) specifies the versioned interchange, the CLI, and the Qiskit operator handoff.

The compiler starts with the frozen finite-fleet export. The classical evaluator supplies all eleven normalized objective slots and weights, active hard groups g1–g23, the two additional plan checks, soft costs, multi-burn and no-burn semantics, and conjunction evidence. A candidate passes locally when all applicable signed residuals are nonpositive. This preserves the exact predecessor model for f5, f7, g15, g19 and g21, including the frozen departures from the printed reference. The [reference crosswalk](../REFERENCE_CROSSWALK.md) and [reference decisions](../REFERENCE_DECISIONS.md) document those conventions. The compiler neither reevaluates orbital trajectories nor calibrates physical safety.

## Mathematical construction and certificates

Fix spacecraft order. For spacecraft i retain its locally feasible plans p, each represented by x_ip. Let a_u be the exported score of variable u, including its local soft costs. Let b_uv be the exported controlled-pair preference for distinct-spacecraft variables u,v. On an exactly-one selection per spacecraft, the classical score is F(x)=Σ a_u x_u + Σ b_uv x_u x_v. Independently enforce incompatible pair exclusion and the fleet fuel cap.

Use objective F plus penalty P for each unit of the following nonnegative terms:

1. For each spacecraft, (Σ_p x_ip − 1)².
2. For each realized forbidden pair, x_u x_v.
3. For each fuel-violating full tuple t, the indicator ∏_(u∈t) x_u.

For one spacecraft the fuel term is diagonal. For two it is quadratic. For k≥3, replace a prefix product with k−2 auxiliary bits in order. For each z=ab, add M(ab − 2az − 2bz + 3z) and use the final prefix auxiliary times the last plan bit for the tuple. The truth table gives zero when consistent and at least M when inconsistent. A chain can save at most P on its one tuple indicator. Since M>P and chains share no auxiliaries, independently restoring every incorrect chain strictly reduces energy for any fixed decision string. Thus the conditional minimum equals the original forbidden-tuple polynomial even outside the one-hot subspace. Tests include three individually pair-feasible loads of 1 under cap 2 and a four-craft nested product. A threshold-preserving integer lattice could reduce resources on suitable inputs. No fuel rounding or lattice assumption is used here.

Expanding selection gives offset Σ_i P, diagonal a_u−P and within-group coefficient 2P. For cross-group variables, add b_uv, a conflict term P if flagged, and a shared-fuel term P for a forbidden pair. With auxiliaries, add the product-gate coefficients above and the final tuple interaction once. This is the upper-triangular convention. Coefficient sources remain separately visible in the artifact, including entries canceled to zero.

Define L as the sum of negative objective coefficients and U as the sum of positive ones. These bound F for every binary string. For small products, verify an incumbent directly and use its exact score T. Otherwise use T=U. Set Δ=max(U−L,1)/1024 and P=T−L+Δ, with M=P+Δ. The relative Δ reserves numerical headroom above the exact strict threshold. Every invalid string has at least one penalty of at least P, including an inconsistent auxiliary, and therefore has energy at least T+Δ. Each feasible, consistent string has score F. The certificate lists the bound, target, unit violation, penalty, and strict margin. This incumbent-assisted bound is generally tighter than using U for all inputs. Exact rational construction and serialization introduce zero coefficient error.

| Instance | L, approximate | P, approximate | Offset, approximate | Verified minimum invalid gap |
|---|---:|---:|---:|---:|
| Finite | 0 | 0.232858205751040 | 0.465716411502079 | 0.116994789772559 |
| Shared fuel | 0 | 0.242946096376414 | 0.485892192752827 | 0.117082680397560 |
| Multievent | −3.833771500870662 | 1.413366064503986 | 2.826732129007971 | 1.417109981985305 |

## Matrices and resource use

The matrices below are displayed at reduced precision. Their exact entries, constant offsets, and variable order are in the linked JSON files.

**[Finite fleet](examples/finite-fleet.qubo.json)**, plans (1,2,3) for each spacecraft

```text
-0.00115822245640207  0.465716411502079  0.465716411502079   0                      0                  0
 0                   -0.116994789772559 0.465716411502079   0                      0                  0
 0                    0                -0.00115822245640207 0                      0                  0
 0                    0                 0                  -0.00115822245640207  0.465716411502079  0.465716411502079
 0                    0                 0                   0                     -0.116994789772559 0.465716411502079
 0                    0                 0                   0                      0                 -0.00115822245640207
```

**[Shared fuel fleet](examples/shared-fuel-fleet.qubo.json)**, plans (1,2,3) for each spacecraft. The cap rejects (1,1), (1,3), (3,1), and (3,3).

```text
-0.01124611308177605 0.485892192752827  0.485892192752827   0.252946096376786  0.010000000000372529 0.252946096376414
 0                  -0.127082680397933 0.485892192752827   0.010000000000372529 0.010000000000372529 0.01
 0                   0                -0.01124611308177605 0.252946096376414  0.01                 0.252946096376414
 0                   0                 0                  -0.01124611308177605 0.485892192752827   0.485892192752827
 0                   0                 0                   0                  -0.127082680397933  0.485892192752827
 0                   0                 0                   0                   0                  -0.01124611308177605
```

**[Coordinated multievent](examples/coordinated-multievent.qubo.json)**, plan (3) and plans (0,1)

```text
-2.265670783980419  1.413366064503986  0
 0                 -2.822988211526652 2.826732129007971
 0                  0                -2.985210698875548
```

| Instance | Raw → retained | Decision + aux | Matrix | Linear / quadratic | Upper density | Coupling graph | Min / max magnitude | Dynamic range | P / largest objective | Z / ZZ |
|---|---|---:|---|---|---:|---|---|---:|---:|---|
| Finite | (4,4) → (3,3) | 6 + 0 | 6×6 | 6 / 6 | 57.14% | Two triangles | 0.00115822 / 0.465716 | 402.10 | 1.0050 | 6 / 6 |
| Shared fuel | (4,4) → (3,3) | 6 + 0 | 6×6 | 6 / 15 | 100% | Complete graph on 6 vertices | 0.01 / 0.485892 | 48.59 | 1.0485 | 6 / 15 |
| Multievent | (4,2) → (1,2) | 3 + 0 | 3×3 | 3 / 2 | 83.33% | Three-vertex path | 1.413366 / 2.985211 | 2.11 | 0.8992 | 3 / 2 |

All coefficients use unit global scale. A common positive scaling can condition magnitudes and preserves ordering with the offset scaled as well. Summing individual coefficient casting errors bounds the error in any basis energy. On the frozen cases the largest Ising binary64 cast bound is 1.92e−16. The smallest observed distinct feasible score gap is 3.72529e−13, in shared fuel. Even twice the cast bound is below this gap. Energy summation and simulation introduce additional error, and exact ties should be classified against the rational reference. No float32 precision guarantee is made.

## Exhaustive acceptance

| Instance | All binary states checked | Feasible classical assignments | Unique optimum | Exact mathematical energy |
|---|---:|---:|---|---|
| Finite | 64 | 9 | (2,2) | 0.23172683195696198 |
| Shared fuel | 64 | 5 | (2,2) | 0.241726831957334509 |
| Multievent | 8 | 1 | (3,1) | −2.4241493538479958 |

The exact mathematical energies use the decimal components in the exports. The corresponding reported executable costs for shared fuel and multievent are 0.2417268319573345 and −2.4241493538479957. Independent enumeration reproduced selection ordering and ties under the exact mathematical convention. All malformed and infeasible binary states exceeded the independently verified optimum by at least the certified margin. The validator compared the reconstructed matrix against the unexpanded term-by-term polynomial on every state, checked both decode and encode, checked all global minimizers, and checked every conditional auxiliary minimum on the small higher-order regression cases.

The Ising check substitutes x_i=(1−Z_i)/2, giving scalar offset e₀+Σ_i Q_ii/2+Σ_(i<j)Q_ij/4, individual Z coefficients −Q_ii/2−Σ_(j≠i)Q_min(i,j),max(i,j)/4, and ZZ coefficients Q_ij/4. Exact energies matched on all 136 frozen binary strings, including offsets. Qiskit operator construction is documented for downstream integration. The acceptance run used the independent rational basis check.

The complete command below ran 117 tests, including the 94 inherited tests and 23 QUBO regression tests. Regression coverage includes no-burn, singleton and empty groups, joint infeasibility, ties, signed pair preferences, zero weights, malformed data, numerical boundaries, three- and four-way fuel, and 30 seeded independent random-instance oracles.

```powershell
# From D:/Q-LEOGaurd/qubo-formulation/optimization
../../.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider
foreach ($name in @('finite-fleet', 'shared-fuel-fleet', 'coordinated-multievent')) {
  ../../.venv/Scripts/python.exe -B -m qubo generate "example-$name.json" --output "qubo/examples/$name.qubo.json"
  ../../.venv/Scripts/python.exe -B -m qubo validate "example-$name.json" --artifact "qubo/examples/$name.qubo.json"
}
```

## Limits and QAOA handoff

The input contract supports a local-plus-pair objective and one shared fleet fuel cap. Other shared resources or higher-order objective structures require a schema and formulation extension. Forbidden-tuple generation has product-size complexity. The compiler rejects fuel-bearing cases exceeding the tuple or auxiliary budget with an explicit diagnostic. For uncapped cases beyond the certificate enumeration budget, it emits an all-state penalty bound with status `uncertified`. Certified infeasible cases return an explicit status with no matrix. No approximate candidate pruning is performed.

Start the subsequent QAOA work with the three exact instance exports and treat reference assignments as acceptance data. Keep rational decoding and feasibility as the source of truth when comparing simulator output. Singleton elimination, shared-prefix auxiliaries, integer lattices, alternative encodings, and constraint-preserving mixers are potential resource optimizations. Validate each transformation against the equivalence gates before adopting it. These small instances provide exact acceptance checks. They do not establish quantum performance or advantage.
