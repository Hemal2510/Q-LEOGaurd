# Proposed reference resolutions

This note compares the printed Final Math Reference with the executable
conventions. The g15, g19, g21 and f7 equations were left unchanged in this round.

## g15 battery energy

The reference on p. 11 prints
(BC_{min}-BC(t_{b,j})-E_{mathrm{burn},j}leq0), and defines
(E_{mathrm{burn},j}) as a positive integral of electrical loads. Under
that sign convention, the printed inequality lets greater consumption make
a low-energy burn easier to accept.

The implementation uses the no-candidate battery forecast (BC_0(t_{b,j}))
and charges all modeled burn and slew expenditures through burn (j). Its
residual is (BC_{min}+sum_{ellle j}E_ell-BC_0(t_{b,j})). This is a
conservative accounting model for the declared synthetic forecast. It does
not solve for charging, eclipse or in-burn power dynamics.

Proposed reference correction for a battery forecast that already reflects
earlier burns:
(BC_{min}+E_{mathrm{burn},j}-BC_{mathrm{start},j}leq0).
The final battery balance is (BC_{mathrm{start},j}-E_{mathrm{burn},j}).
When (BC_{min}=100) J, (BC_{mathrm{start},j}=110) J, and
(E_{mathrm{burn},j}=30) J, the printed residual is (-40) J while the
corrected residual is (+20) J. The burn leaves 80 J, below reserve.
If the no-candidate forecast is 150 J and a previous burn consumed 40 J, the
implementation also gives (100+40+30-150=+20) J. The earlier 40 J must
only be counted once.

## g19 spacing between commands

The reference on pp. 11–12 gives
(t_{mathrm{sep}}-|t_i-t_j|leq0) with
(t_{mathrm{sep}}geq	au_{max}+t_{mathrm{cool}}) and then gives
(t_igeq t_j+	au_j+t_{mathrm{sep}}) or
(t_jgeq t_i+	au_i+t_{mathrm{sep}}). The first version is start-to-start.
The second version starts the same separation interval after the earlier
burn ends. They differ by the earlier burn's duration.

The implementation checks either ordering with end-to-start cooldown
(c=t_{mathrm{cool}}):
(min(t_i+	au_i+c-t_j, t_j+	au_j+c-t_i)leq0).
It checks pairs on the same spacecraft, including known existing commands.
The synthetic project scope has no shared fleet command resource.

Proposed reference correction: define one explicit end-to-start command
gap (c_{mathrm{cmd}}) and use the implementation's disjunction with
that gap. Use the physical cooldown as the baseline gap when there is no
separate command policy. A command shared by events is one physical burn
with multiple event references. With a burn at 100 s lasting 20 s, a
second at 145 s, and cooldown 20 s, the actual gap is 25 s and the current
residual is (-5) s. With (t_{mathrm{sep}}=40) s, the printed
start-to-start residual is (-5) s and the printed disjunction's residual
for the same ordering is (+15) s.

## g21 covariance epoch and age

Reference p. 12 calls for both primary and own position covariance at TCA
and an age at the latest allowed burn time, as a candidate-independent
data-quality gate. Its age symbol is also written as first burn minus OD
epoch. The implementation uses input position blocks and age at the first
candidate burn, or at the scenario epoch for no burn. It checks covariance
positive definiteness, negative age, and the largest standard deviation
(sqrt{lambda_{max}(P_{rr})}), in meters.

Recommended resolution: precompute the no-burn covariance for each event
participant at the declared nominal TCA, and apply the age term at a
declared latest permitted command epoch. Keep maneuver-conditioned
covariance inside the candidate-specific Pc check. For example, an epoch
standard deviation of 5 m, nominal-TCA standard deviation of 45 m, zero age
growth and a 30 m cap pass the current epoch-based comparison and fail the
proposed event-specific comparison. Document whether the age term models
additional epistemic uncertainty so that it does not duplicate propagation.

## f7 integration horizon

The reference defines (H_{m geom}=[t_{b,1},t_f]) while f7 explicitly
includes preparation and recovery in each outage interval. The implementation
integrates over the union, clips its start at the scenario epoch, and does
not clip its end to (t_f). For unit demand, a burn at 100 s lasting 10 s,
20 s of preparation and 30 s of recovery, with (t_f=125) s and scenario
epoch 0 s, gives 60 demand-seconds today and 25 with the reference's
geometry horizon.

Recommended resolution: define a separate service-accounting window
([t_0,t_f]), where (t_0) is the declared baseline epoch, and intersect
the outage union with that window. The example then gives 45 demand-seconds
and retains pre-burn preparation. If policy requires recovery beyond (t_f)
to count, extend the service horizon explicitly for all candidates.
