"""Regenerate the labelled DXF/PDF smoke-test fixtures in this folder."""

from __future__ import annotations

import sys
from pathlib import Path

import fitz
import ezdxf

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.sample_plan import create_sample_dxf


def build_dxf() -> Path:
    path = create_sample_dxf(ROOT / "niyamai-labelled-residential-500sqm.dxf")
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    msp.add_text("TOTAL BUILT UP AREA 900 SQ.M", height=350).set_placement((1000, 27000))
    msp.add_text("BUILDING HEIGHT 12 M", height=350).set_placement((1000, 27500))
    doc.saveas(path)
    return path


def build_pdf() -> Path:
    path = ROOT / "niyamai-labelled-residential-500sqm.pdf"
    doc = fitz.open()
    page = doc.new_page(width=1190.55, height=841.89)

    navy = (0.12, 0.23, 0.43)
    blue = (0.22, 0.42, 0.70)
    grey = (0.28, 0.34, 0.42)
    pale = (0.91, 0.94, 0.97)
    page.draw_rect(fitz.Rect(0, 0, 1190.55, 110), color=None, fill=navy)
    page.insert_text((62, 48), "NIYAMAI  /  LABELLED SAMPLE PLAN", fontsize=24, color=(1, 1, 1))
    page.insert_text((62, 79), "Synthetic test drawing · values are illustrative · not for construction", fontsize=12,
                     color=(0.88, 0.92, 0.98))

    # Site and footprint are deliberately schematic; explicit callouts are the test oracle.
    plot = fitz.Rect(85, 170, 685, 650)
    building = fitz.Rect(180, 285, 570, 595)
    page.draw_rect(plot, color=blue, width=2)
    page.draw_rect(building, color=navy, width=2.5, fill=(0.96, 0.97, 0.99), fill_opacity=1)
    page.draw_line((360, 285), (360, 595), color=blue, width=1.4)
    page.draw_line((180, 440), (570, 440), color=blue, width=1.4)
    page.draw_line((360, 520), (570, 520), color=blue, width=1.2)
    for pos, label in [
        ((230, 365), "LIVING"), ((410, 365), "DINING"),
        ((235, 510), "BEDROOM"), ((400, 485), "KITCHEN"),
        ((410, 560), "BEDROOM 2"),
    ]:
        page.insert_text(pos, label, fontsize=12, color=grey)

    # Simple dimension arrows and street band add plan-reading context.
    page.draw_line((85, 145), (685, 145), color=grey, width=1)
    page.insert_text((340, 137), "25 m site depth", fontsize=10, color=grey)
    page.draw_rect(fitz.Rect(85, 675, 685, 730), color=None, fill=pale)
    page.insert_text((315, 710), "15 m ROAD", fontsize=14, color=navy)
    page.insert_text((102, 662), "FRONT", fontsize=9, color=grey)
    page.insert_text((102, 160), "REAR", fontsize=9, color=grey)

    page.draw_rect(fitz.Rect(725, 160, 1125, 730), color=(0.78, 0.82, 0.88), width=1)
    page.insert_text((755, 198), "PROJECT DATA", fontsize=16, color=navy)
    callouts = [
        "PLOT AREA: 500 SQ.M",
        "GROUND COVERAGE AREA: 320 SQ.M",
        "TOTAL BUILT UP AREA: 900 SQ.M",
        "ROAD WIDTH: 15 M",
        "FRONT SETBACK: 3 M",
        "REAR SETBACK: 2 M",
        "SIDE SETBACK: 2 M",
        "BUILDING HEIGHT: 12 M",
        "FLOORS: G+3",
        "PARKING: 6 NOS",
    ]
    for index, label in enumerate(callouts):
        y = 240 + index * 36
        page.draw_line((755, y + 8), (1095, y + 8), color=(0.87, 0.89, 0.92), width=0.6)
        page.insert_text((755, y), label, fontsize=11.5, color=grey)
    page.insert_text((88, 790), "TEST FIXTURE — confirm all values against a source drawing; never use for statutory decisions.",
                     fontsize=10, color=grey)

    doc.set_metadata({
        "title": "NiyamAI labelled residential test plan",
        "author": "NiyamAI test fixture",
        "subject": "Synthetic sample for testing explicit-label extraction",
    })
    path.write_bytes(doc.tobytes())
    doc.close()
    return path


if __name__ == "__main__":
    for generated in (build_dxf(), build_pdf()):
        print(generated)
