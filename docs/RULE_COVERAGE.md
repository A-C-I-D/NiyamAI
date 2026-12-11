# Compliance rule coverage

## Current automated checks

The engine has eight deterministic checks. It evaluates only the values and
applicability conditions supplied in the knowledge base; having a rule does not
mean the relevant official parameter has been verified.

| Check | Engine input / evidence key | Important limitation |
|---|---|---|
| Floor Space Index (FSI) | Plot area, built-up area / `fsi_permissible` | FSI depends on authority, land use, road width, plot and provision-specific conditions. |
| Ground coverage | Plot area, coverage area / `ground_coverage_permissible` | Must be curated for the right building and site context. |
| Front setback | Front setback / `front_setback_min` | Does not model all height, road, projection and special-building tables. |
| Side setback | Narrower of left/right setbacks / `side_setback_min` | Does not model all height, side, fire-access and special-building cases. |
| Rear setback | Rear setback / `rear_setback_min` | Context and exceptions must be represented in verified conditions. |
| Building height | Height / `building_height_max` | Does not resolve every road, aviation, fire, heritage or special approval constraint. |
| Abutting road width | Road width / `road_width_min` | A single minimum is not a substitute for authority-specific access rules or road-widening lines. |
| Parking quantity | Built-up area, provided spaces / `parking_rate_per_100sqm` | One rate cannot capture all occupancy/use schedules, visitor parking, accessible bays, dimensions or circulation. |

## Known checks not implemented as deterministic rules

These are candidates for future scope, not assertions that every project needs
each one. They require verified provisions, applicability conditions, inputs,
and boundary tests before implementation:

1. **Applicability and zoning:** authority/jurisdiction exclusions, land-use
   zone, permitted use, plot eligibility, reservations and development-plan
   constraints.
2. **Setback/open-space schedules:** height- and road-dependent tables,
   projections, special buildings, margins around individual wings, and fire
   access requirements.
3. **Parking design:** use-specific schedules, visitor/accessible parking,
   bay and aisle dimensions, ramp geometry and maneuvering.
4. **Fire and life safety:** fire tender access, exits, stairs, travel distance,
   fire lifts and applicable NOC triggers.
5. **Accessibility:** accessible route, ramps, lifts, toilets and parking where
   applicable.
6. **Site/layout and services:** amenity/open space, recreational space,
   internal roads, drainage, rainwater harvesting, solar and other applicable
   infrastructure requirements.
7. **Special overlays and approvals:** heritage, airport height, coastal,
   environmental, hill-station, industrial, slum-rehabilitation and other
   authority-specific controls.

## Recommended order

Before adding a rule, choose the supported authority/area and building
occupancies, identify the exact official clauses and amendments, define the
required project inputs, then add the rule with compliant, violating, boundary,
missing-input, unverified-evidence and conflicting-evidence cases. Do not enable
a new rule with demonstration values.
