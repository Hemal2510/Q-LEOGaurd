# Orbital propagation and conjunction forecasting

## State and time contract

All catalog objects use Earth-centred Cartesian metres and metres per second. A catalog
has one reference instant. SGP4 is evaluated for **every** TLE at that UTC instant.
The SGP4 TEME axes at that instant define the axes carried unchanged by the numerical
integrator. Positions and velocities undergo only the km-to-m scaling on input because
they already share those axes. This is a local inertial approximation identified as
`TEME_AT_CATALOG_EPOCH`, not a transformation to GCRF or ITRF. Offline states use
the declared synthetic orientation at 2025-01-01T00:00:00Z. The current data contract
does not admit imported Cartesian states in an arbitrary named frame.

State epochs and TCA are Unix UTC seconds. Elapsed simulation time is derived from
one origin and a relative counter. UTC approximates UT1 for the displayed Greenwich
rotation and approximates dynamical time for the low-precision body ephemerides.
Polar motion, nutation corrections between mean-of-date body directions and the
frozen TEME axes, and Earth-orientation data are omitted. This approximation is meant
for short arcs, not transformation of archival ephemerides or precise Earth-fixed
coordinates. SGP4 initial states are propagated numerically after ingestion. The model
handoff has no refit and does not represent fresh orbit determination.

Catalog admission rejects duplicate IDs, non-finite values, mixed epochs, states below
the spherical surface, and states with nonnegative two-body orbital energy. The simulator
reports objects that fail during propagation. Rejection is checked at endpoints and does
not locate re-entry to sub-step accuracy; even a valid initial state can have an
Earth-intersecting osculating orbit. Synthetic injection uses the current simulation epoch
and the same admission policy. Geometry construction in the scenario generator remains
outside this milestone.

## Force and integration equations

- Central gravity remains `-mu r/|r|^3`. J2 uses WGS-84 equatorial radius
  (6,378,137 m) rather than the mean radius. With `q = z/|r|`, its components
  are proportional to `[x(5q²-1), y(5q²-1), z(5q²-3)]` with factor
  `3 J2 mu Re²/(2|r|^5)`. The force pole is the frozen Z axis.
- Drag is `-rho Cd A/(2m) |vrel| vrel`, with `vrel = v - omega × r`.
  The previous sparse layers jumped at boundaries and switched drag off below 200 km.
  Nominal density is now log-interpolated between altitude anchors, with low-altitude
  extrapolation bounded at 120 km and taper above 1,000 km. It uses spherical
  geometric altitude, rigid co-rotation, and no space-weather or wind data.
- SRP remains `P0 Cr (A/m) (AU/d)^2` away from the Sun. It now multiplies by
  the unocculted angular-disc fraction, replacing a binary cylindrical shadow.
  This uses spherical bodies and uniform solar brightness.
- Sun and Moon terms remain Earth-relative third-body tides
  `mu_body ((R-r)/|R-r|³ - R/|R|³)`. Unix-zero coplanar circular motions
  were replaced with a low-precision solar longitude/range model and leading lunar
  longitude, latitude and range terms. The ecliptic vectors are rotated by mean
  obliquity. This is not a precision ephemeris.
- The RK4 step is retained as the building block. For step h, use one full step
  and two half steps, then apply `fine + (fine - coarse)/15`. The default maximum
  is 12 s after the original 30 s trial failed both seven-day LEO test tolerances.
  The extrapolation improves smooth-arc accuracy; the integrator does not claim
  a fixed order across force or trajectory discontinuities. Changing force toggles
  applies to future steps from the current state. The forecast and display previews
  share the force factory and propagation function.

References: [CCSDS Navigation Data Conventions](https://ccsds.org/Pubs/500x0g4.pdf),
[Vallado on SGP4 and TEME](https://www.agi.com/getmedia/39407050-3825-45bc-b794-23e09397a8ad/SGP4-Orbit-Determination.pdf),
[USNO approximate solar coordinates](https://aa.usno.navy.mil/faq/sun_approx),
[low-order lunar elements](https://aa.quae.nl/en/reken/hemelpositie.html), and
[nominal atmosphere reference values](https://eprints.soton.ac.uk/447843/1/Gian_Luigi_Somma_Thesis.pdf).

## Screening and refinement

The former osculating radial bucket screen could reject close paths with disjoint
radial bands and cross-regime encounters. The forecast now advances a single rolling
catalog. For each interval, its Hermite segment is represented by Bezier points
`[r0, r0 + h v0/3, r1 - h v1/3, r1]`. The convex-hull property guarantees that the
cubic lies in the axis-aligned bounds of those four points. Sweep the X bounds,
then reject only if a Y or Z gap exceeds the screening threshold plus a 0.01 m
floating-point buffer. This is conservative for the interpolated tracks and
included objects. It is not a certificate about the continuous physical trajectory
or objects outside the input catalog. Cost is O(n log n + k) per segment for
sorting and X-overlap enumeration, with k quadratic in the worst case. Memory
holds a rolling segment plus events rather than a full fleet ephemeris.

Relative position is a cubic and half the derivative of squared separation is a
quintic. Recursively locating the derivative roots partitions that quintic into
monotone intervals. Bisection refines sign changes to 1e-10 of the segment;
classified negative-to-positive roots become local minima. Smooth sample-knot
minima and bounded forecast endpoints have explicit handling. A constant close
separation yields a start-boundary record. A final partial segment ends at the exact
requested horizon. The default evaluation interval is 20 s and can be configured
between 1 and 60 s. Even when propagation substeps are smaller, coarse interpolation
can hide physically real minima in high-curvature or poorly represented trajectories.
Very flat minima, near-multiple numerical roots, and threshold decisions within the
interpolation or model error deserve a tighter-cadence check.

The previous docking table only contained commented placeholders. A docking
exclusion now requires a source and a verified time interval covering the whole
segment; no unverified live pair is excluded.

## Probability and lifecycle

The default displays covariance unavailable for a TLE-only catalog. The optional
mode assumes independent isotropic position uncertainty, 2 km per object with
2 km/day linear sigma growth from the request snapshot. Projection onto a plane
normal to relative velocity leaves the same isotropic variance; the combined
variance is the sum. Midpoint quadrature integrates the displaced 2D Gaussian
over the sum of the effective hard-body radii (area-equivalent or 10 m per object).
The numerical integral replaces the constant-density approximation. Modeled Pc is
withheld for boundary minima and passages for which four combined sigmas take
more than 60 s to traverse. The cutoff is a screening assumption, not a validated
short-encounter classifier. No measured covariance, cross-correlation, or
time-integrated probability is represented. Distance severity uses 200 m and
1 km category boundaries; it does not trigger maneuvers. See
[NASA's risk assessment overview](https://www.nasa.gov/cara/step-2-close-approach-risk-assessment/).

The worker receives an immutable catalog snapshot, its epoch, force names, and
config revision with a unique snapshot ID. Changes that invalidate a forecast
terminate its worker and make late messages ineligible. Cancellation, progress,
failure, and completion are visible. The store keeps multiple minima per pair,
matches nearby predictions one-to-one on refresh, and does not archive old
forecast boundary estimates as completed interior encounters. Future predictions
become active or completed against the simulation clock. These are computed
forecasts, not observations of collisions. Live highlighting consumes the same
forecast instead of reconciling against a second linear detector.

The Earth texture orientation and lighting both use the simulation epoch; the
shader works with world-space normals and Sun direction. Trajectory previews
are bounded, regenerated after catalog/force changes and on simulation-hour
boundaries, and built incrementally on animation frames. These previews show
the modeled orbital arcs without claiming a continuously refreshed authoritative
ephemeris.

## Local validation results

The two-body seven-day comparison uses an independent analytical Kepler solver
in the test suite. Errors below are endpoint position norms for the 12 s cap.

| Orbit | Position error |
| --- | ---: |
| Circular LEO, a = 6,900 km | 0.8583 m |
| Eccentric LEO, a = 8,200 km, e = 0.16 | 0.3756 m |
| Eccentric MEO, a = 26,560 km, e = 0.10 | 0.0713 mm |
| Circular GEO, a = 42,164 km | 0.0551 mm |

The larger circular LEO relative energy and angular-momentum errors were
2.49e-10 and 1.25e-10. For the eccentric LEO one-day case, endpoint position
error was 886.7 m with plain RK4 at 60 s, 21.17 m with extrapolated RK4 at
60 s, and 0.661 m with extrapolated RK4 at 30 s. These are integration
errors for ideal two-body reference trajectories. They do not estimate
real TLE or perturbed-orbit truth error.

Analytical conjunction fixtures include two simultaneous straight-line events at
24 s (100 m and 120 m), four counter-rotating cross-regime events at approximately
121.310145, 3932.380751, 7743.451357 and 11554.521963 s (1,000 m each),
and an eccentric perigee crossing at 73 s (near-zero separation). Separate
tests exercise slow and co-moving cases, window boundaries, multiple minima in a
single segment, and cross-checking broad-phase candidates against exhaustive
sampling.

Representative local Node execution with all six forces and 20 s sampling took
about 4.1 s for three objects over seven days and 1.14 s for a sparse 30-object
catalog over six hours. In a deliberately dense one-hour, 30-object case it
took about 0.63 s, examining 78,300 candidates and returning 57 events.
These were single engineering observations, including propagation, screening,
and refinement. They do not measure browser rendering or establish a full-catalog
service latency target.

## Main implementation files

- State and time: `src/models/satellite.ts`, `src/core/physics/orbitState.ts`,
  `src/data/tle/tleLoader.ts`, `src/data/fixtures/offlineCatalog.ts`,
  `src/simulation/TimeController.ts`.
- Dynamics: `src/core/physics/propagator.ts`, `src/core/physics/forces/`,
  `src/core/ephemeris/`, `src/config/constants.ts`, `src/config/simConfig.ts`.
- Screening: `src/simulation/ConjunctionCoarseFilter.ts`,
  `src/simulation/ConjunctionDetector.ts`, `src/config/conjunctionConfig.ts`,
  `src/config/dockedObjectGroups.ts`, `src/core/physics/CollisionProbability.ts`.
- Forecast and state: `src/simulation/ConjunctionForecastWorker.ts`,
  `src/simulation/conjunctionForecast.worker.ts`, `src/simulation/ForecastJob.ts`,
  `src/simulation/Conjunctionstore.ts`, `src/simulation/SimulationEngine.ts`,
  `src/simulation/SimulationState.ts`, `src/models/conjunction*.ts`.
- UI: `Earth.tsx`, `OrbitPaths.tsx`, `Satellites.tsx`, and `ConjunctionDrawer.tsx`
  under `src/features/visualization/`. Scenario modules only received
  shared propagation and state-admission interface changes.
- Validation: `tests/propagation.unit.spec.ts`, `tests/conjunction.unit.spec.ts`,
  `tests/orbital.unit.spec.ts`, and `tests/platform.browser.spec.ts`.
