# UDCPR 2020 — Demonstration Extract (NOT AUTHORITATIVE)

> **DEMONSTRATION DATA — NOT FOR STATUTORY USE.**
>
> This file exists so the application can be evaluated end-to-end before an
> administrator ingests the official UDCPR PDF. The values below are
> illustrative and are deliberately marked with document status `demo`.
> Every parameter is unverified and the report carries a demonstration banner.
>
> Replace this document with the official UDCPR 2020 PDF (and its amendments)
> through the Knowledge Base screen, verify each extracted parameter against
> the cited page and clause, and mark the document `verified` before relying on
> any result for real work.

## 5. Floor Space Index

For residential buildings on plots abutting roads of width 12 m or more, the permissible FSI shall be 1.20.

For residential buildings on plots abutting roads of width 9 m or more but less than 12 m, the permissible FSI shall be 1.10.

For commercial buildings on plots abutting roads of width 9 m or more, the permissible FSI shall be 1.50.

:::parameter
key: fsi_permissible
label: Permissible FSI - residential, road 12 m or more
building_types: residential
min_road_width: 12
value: 1.20
unit: ratio
clause: 5.2
page: 12
quote: For residential buildings on plots abutting roads of width 12 m or more, the permissible FSI shall be 1.20.
:::

:::parameter
key: fsi_permissible
label: Permissible FSI - residential, road 9 m to less than 12 m
building_types: residential
min_road_width: 9
max_road_width: 11.99
value: 1.10
unit: ratio
clause: 5.3
page: 12
quote: For residential buildings on plots abutting roads of width 9 m or more but less than 12 m, the permissible FSI shall be 1.10.
:::

:::parameter
key: fsi_permissible
label: Permissible FSI - commercial, road 9 m or more
building_types: commercial
min_road_width: 9
value: 1.50
unit: ratio
clause: 5.5
page: 13
quote: For commercial buildings on plots abutting roads of width 9 m or more, the permissible FSI shall be 1.50.
:::

## 6. Ground Coverage

For residential buildings, the permissible ground coverage shall be 55 percent of the plot area.

For commercial buildings, the permissible ground coverage shall be 50 percent of the plot area.

For industrial buildings, the permissible ground coverage shall be 45 percent of the plot area.

:::parameter
key: ground_coverage_permissible
label: Permissible ground coverage - residential
building_types: residential
value: 55
unit: %
clause: 6.1
page: 15
quote: For residential buildings, the permissible ground coverage shall be 55 percent of the plot area.
:::

:::parameter
key: ground_coverage_permissible
label: Permissible ground coverage - commercial
building_types: commercial
value: 50
unit: %
clause: 6.2
page: 15
quote: For commercial buildings, the permissible ground coverage shall be 50 percent of the plot area.
:::

:::parameter
key: ground_coverage_permissible
label: Permissible ground coverage - industrial
building_types: industrial
value: 45
unit: %
clause: 6.3
page: 15
quote: For industrial buildings, the permissible ground coverage shall be 45 percent of the plot area.
:::

## 7. Setbacks and Open Spaces

For all building types, the minimum front setback shall be 3.0 m.

For all building types, the minimum side setback shall be 2.0 m.

For all building types, the minimum rear setback shall be 2.0 m.

:::parameter
key: front_setback_min
label: Minimum front setback
value: 3.0
unit: m
clause: 7.1
page: 18
quote: For all building types, the minimum front setback shall be 3.0 m.
:::

:::parameter
key: side_setback_min
label: Minimum side setback
value: 2.0
unit: m
clause: 7.2
page: 18
quote: For all building types, the minimum side setback shall be 2.0 m.
:::

:::parameter
key: rear_setback_min
label: Minimum rear setback
value: 2.0
unit: m
clause: 7.3
page: 18
quote: For all building types, the minimum rear setback shall be 2.0 m.
:::

## 8. Building Height and Road Width

For buildings abutting roads of width 9 m or more, the maximum permissible building height shall be 15.0 m.

No development permission shall be granted on a plot that does not abut a road of at least 9.0 m width.

:::parameter
key: building_height_max
label: Maximum building height - road 9 m or more
min_road_width: 9
value: 15.0
unit: m
clause: 8.1
page: 21
quote: For buildings abutting roads of width 9 m or more, the maximum permissible building height shall be 15.0 m.
:::

:::parameter
key: road_width_min
label: Minimum road width for development permission
value: 9.0
unit: m
clause: 8.4
page: 22
quote: No development permission shall be granted on a plot that does not abut a road of at least 9.0 m width.
:::

## 9. Parking

For residential buildings, one car parking space shall be provided per 100 sq.m of built-up area.

For commercial buildings, one and a half car parking spaces shall be provided per 100 sq.m of built-up area.

:::parameter
key: parking_rate_per_100sqm
label: Parking requirement - residential
building_types: residential
value: 1.0
unit: spaces/100 sq.m
clause: 9.1
page: 25
quote: For residential buildings, one car parking space shall be provided per 100 sq.m of built-up area.
:::

:::parameter
key: parking_rate_per_100sqm
label: Parking requirement - commercial
building_types: commercial
value: 1.5
unit: spaces/100 sq.m
clause: 9.2
page: 25
quote: For commercial buildings, one and a half car parking spaces shall be provided per 100 sq.m of built-up area.
:::

## 10. Verification Note

These extracts are illustrative. The official Unified Development Control and
Promotion Regulations, 2020 (Maharashtra) and all applicable amendments,
corrigenda and government resolutions remain the only authoritative sources.
