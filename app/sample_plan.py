"""Generate a small sample DXF building plan for demos and tests."""

from __future__ import annotations

from pathlib import Path


def create_sample_dxf(path: str | Path) -> Path:
    import ezdxf

    path = Path(path)
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # millimetres
    msp = doc.modelspace()

    for name, color in (("PLOT", 3), ("BUILDING", 5), ("ROAD", 4), ("PARKING", 2), ("TEXT", 7)):
        if name not in doc.layers:
            doc.layers.add(name, color=color)

    # Plot 20 m x 25 m = 500 sq.m
    msp.add_lwpolyline(
        [(0, 0), (20000, 0), (20000, 25000), (0, 25000)],
        close=True, dxfattribs={"layer": "PLOT"},
    )
    # Building footprint 16 m x 20 m = 320 sq.m, setbacks 2 m sides / 3 m front / 2 m rear
    msp.add_lwpolyline(
        [(2000, 3000), (18000, 3000), (18000, 23000), (2000, 23000)],
        close=True, dxfattribs={"layer": "BUILDING"},
    )
    # Road strip 20 m long x 15 m wide
    msp.add_lwpolyline(
        [(-2000, -15000), (22000, -15000), (22000, 0), (-2000, 0)],
        close=True, dxfattribs={"layer": "ROAD"},
    )

    texts = [
        ("PLOT AREA 500 SQ.M", (1000, 26000)),
        ("GROUND COVERAGE AREA 320 SQ.M", (1000, 25500)),
        ("GROUND FLOOR", (3000, 12000)),
        ("FIRST FLOOR", (3000, 10000)),
        ("SECOND FLOOR", (3000, 8000)),
        ("THIRD FLOOR", (3000, 6000)),
        ("ROAD WIDTH 15 M", (6000, -7500)),
        ("FRONT SETBACK 3 M", (6000, 1000)),
        ("REAR SETBACK 2 M", (6000, 23500)),
        ("SIDE SETBACK 2 M", (18500, 12000)),
        ("PARKING 6 NOS", (22000, -3000)),
    ]
    for text, position in texts:
        msp.add_text(text, height=350, dxfattribs={"layer": "TEXT"}).set_placement(position)

    # Six parking block inserts.
    if "CAR" not in doc.blocks:
        block = doc.blocks.new(name="CAR")
        block.add_lwpolyline([(0, 0), (2500, 0), (2500, 5000), (0, 5000)], close=True)
    for index in range(6):
        msp.add_blockref("CAR", (23000 + (index % 2) * 3000, -14000 + (index // 2) * 6000),
                         dxfattribs={"layer": "PARKING"})

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(path)
    return path
