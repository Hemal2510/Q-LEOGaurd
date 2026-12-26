# Final Math Reference crosswalk

Source: Q-LEOGuard_Math_Reference_Final.pdf, 13 numbered pages, SHA-256
`3c4177b4ae3c0610d8a563873750c1d0c963b100c9e34fc8d8a106c31ba5e3b8`.
Compared directly using Poppler layout extraction against the Python code based on
`bf53026e3412dbc413ad01b191571d2e4c372f7a`.

## Conventions and derived quantities

| Reference | Current implementation and disposition |
| --- | --- |
| §§1–2.1 | SI, ECI state, RTN unit axes, increasing start times and magnitude shares agree. The impulse is applied at the midpoint and its RTN basis uses the midpoint state. The reference labels the RTN rotation with the start time. Freeze the convention before asserting literal parity. The fleet model currently selects complete plans per spacecraft. It lacks the reference scheduler's separate event plans and priorities. |
| §1.1 | Reference separates encounter, secondary, geometry and debris horizons. The fleet path accepts explicit event windows and nominal TCAs on top of the background screening horizon. The synthetic f5 provider has a separate, common evaluation epoch. |
| Eqs. (1)–(3) | The mass chain, individual and total propellant and full-thrust duration agree with the constant-Isp ideal equations. |
| Eqs. (4)–(5) | Bracketed roots of the distance-rate function plus arc boundaries implement the stated search over a declared interval. Sampling does not guarantee every stationary point is bracketed. |
| Eq. (6) | The independent-object, short rectilinear Gaussian disk integral agrees with the stated projection and covariance convention. The implementation injects execution-error velocity covariance at each impulse and propagates subsequent coasts. Slow encounters and reliability outside this regime remain unqualified. |

## Objective equations

| Row | Agreement and differences | Scale |
| --- | --- | --- |
| f1 | Negative capped primary separation. The implementation permits cap equal to safe distance. The reference requires a strictly larger cap. | m, bounded magnitude by cap / scale |
| f2 | Logarithmic excess relative to the configured Pc limit, including the configured floor. Geometric TCA is the current evaluation epoch. | log10 units, one unit per decade when scale is 1 |
| f3 | Total propellant over all burns. | kg, nonnegative |
| f4 | Action-lead Mode B, with capped nominal lead. Mode A can be represented by zero weight. No burn uses neutral lead. | s, bounded above in reward magnitude by cap / scale for feasible plans |
| f5 | Wrapped mean longitude and squared component ratios agree. The synthetic provider computes candidate and nominal Kepler mean equinoctial elements at one common epoch, within the prograde elliptic scope. The evaluator also permits legacy caller-supplied differences and an adjustable overall scale. | Component scales in m, dimensionless and rad, plus a dimensionless overall scale |
| f6 | Squares positive deficits as specified. Current adapter uses one common floor preference and does not automatically include the primary's later re-encounters. | m before squaring, nonnegative sum of squares |
| f7 | Integrates service demand over the union of outages. The current implementation clips at the scenario epoch only. The reference integrates over its declared geometry horizon, beginning at the first burn. | s of equivalent full demand, nonnegative |
| f8 | Time mean of the supplied already-scaled squared relative deviations. The scenario adapter does not generate candidate-dependent partner histories or normalize the physical position and velocity components itself. | Dimensionless after caller-side position and velocity scaling, nonnegative |
| f9 | Burn count and summed consecutive ECI turns agree. | count and rad, nonnegative |
| f10 | Sum of squared distances from starts to preferred time sets. Empty preferences give neutral score. | s before squaring, nonnegative |
| f11 | Integration of an externally supplied rate agrees if the input is density × relative speed × effective area. The PDF displays an apparent superscript 2 on relative speed while the stated impact-count units require speed to the first power. That notation needs confirmation if enabled. | expected impacts, nonnegative |
| §4 and §6 | Weighted sum and separate one-sided squared soft penalties agree. Hard constraints remain hard. The code accepts arbitrary nonnegative weights, including all zero. The reference calls for weights summing to unity. A global weight rescale also changes the trade-off against any separate soft or pair costs. |

The default scales are fixed engineering inputs, not data-derived bounds. The
reference calls for typical normalized values of order one. That must be checked
on the declared experiment set. Missing active observables must not be replaced
with constants. An unapplied BWM vector cannot establish scale calibration.

## Hard residual equations

| Row | Agreement and differences |
| --- | --- |
| g1 | Reference subtracts the miss from a safety floor that includes the intended HBR/buffer. The implementation also applies an independent HBR floor. |
| g2 | Pc minus configured limit agrees under the supported probability model. |
| g3 | Reference checks distance and Pc per secondary over Hsec. Current fixed-object adapter uses common limits, separate HBR floors, one detected geometric minimum per pair, and omits subsequent encounters with the designated primary as secondary events. |
| g4 | Fuel used minus available fuel agrees. |
| g5 | Implementation enforces reserve minus remaining fuel. This agrees with the reference's stated meaning and its parenthesized remainder equation. |
| g6 | Total magnitude minus cap agrees. The reference cap is described per event. The fleet local evaluator applies it per complete plan. |
| g7 | Formula and full-thrust assumptions agree. |
| g8 | Unit axis is checked at plan construction. Thrust-cone margin is supplied. Inertial consecutive slew agrees after the first burn. The first gap uses earliest approved upload completion and latency, while the reference refers to upload time. |
| g9 | Minimum firing magnitude agrees. |
| g10 | Interburn cooldown agrees. Current rolling duty measures actual occupied time, including intersecting intervals that start before the window. The reference displayed sum keys on burn start membership. These are distinct interpretations. |
| g11 | Single-event deadline formula agrees. Explicit events apply the formula to the last assigned burn, with event nominal TCA, refined geometric TCA and actor-specific deadline. |
| g12 | Entire burn must fit an interval. The reference says containment in the union of valid times. Adjacent/overlapping entries require an explicit union convention. |
| g13 | Latest fitting upload plus configured duration/latency agrees with the stored-command formula. The text describing whether latency already includes upload is ambiguous. |
| g14 | Approval and review before upload agree semantically. Current candidate residuals check review against each upload. |
| g15 | Printed reference subtracts positive burn energy from the residual. The implementation adds positive energy use to minimum required battery energy, using cumulative energy versus an externally supplied unburned baseline. |
| g16 | Exponential interburn cooling and linear burn heating agree. First-burn initial temperature is supplied. |
| g17 | Full thrust over lowest remaining mass agrees. The optional scenario-level worst-case gate is not applied. |
| g18 | Osculating perigee, apogee and bound-orbit residuals agree under the spherical altitude convention. |
| g19 | Reference prints both a start-to-start separation and a duration-plus-separation disjunction. Current code uses symmetric end-to-start cooldown and checks existing events. The fleet stage has no shared command resource. |
| g20 | Takes supplied partner minima and a common distance floor. Candidate-dependent partner geometry and covariance buffer providers are absent. |
| g21 | Partial. Code checks epoch position covariances plus age at candidate first burn or epoch. Reference specifies encounter-time position covariance and the latest allowed burn time as a preflight gate. |
| g22 | First fitting telemetry slot plus verification/correction reserve against nominal TCA agrees for a single event. Explicit events apply the check per actor/event using its assigned burn end, telemetry windows and deadline. |
| g23 | Flags and fuel accounting agree for supplied disposal estimates. Candidate-dependent lifetime or disposal modeling is absent. |

The reference also marks policy thresholds, horizon lengths and mission
conventions for confirmation. These differences are open or documented
synthetic limitations. No existing hard gate was removed by this branch.
