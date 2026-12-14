"""Build the one-page project dashboard from the files in reports/.

Writes docs/dashboard.svg (shown in the README) and docs/index.html (the same
dashboard with hover tooltips and the data behind every chart).

Usage:
    python -m port_ops.dashboard            # reads reports/, writes docs/
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from pathlib import Path

from . import svgkit as k
from .generate_data import YARD_CAPACITY_TEU

ROOT = Path(__file__).resolve().parents[2]
REPO_URL = "https://github.com/Scarface96/port-terminal-operations-analytics"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _rows(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def pct(v, d=0):
    return f"{round(v * 100 + 1e-9, d):.{d}f}%"


def build_dashboard(reports: Path) -> k.Dashboard:
    f = json.loads((reports / "findings.json").read_text())
    monthly = _rows(reports / "monthly_kpis.csv")
    bands = [{"band": r["band"], "weeks": int(r["weeks"]), "avg_hours_to_berth": float(r["avg_hours_to_berth"])}
             for r in _rows(reports / "waiting_time_by_weekly_occupancy.csv")]
    yard = _rows(reports / "daily_yard_inventory.csv")
    vclass = _rows(reports / "kpis_by_vessel_class.csv")
    lines_rel = _rows(reports / "schedule_reliability_by_line.csv")

    avg_wait = f["total_vessel_hours_to_berth"] / f["vessel_calls"]
    ratio = bands[-1]["avg_hours_to_berth"] / bands[0]["avg_hours_to_berth"]
    occ = [float(r["berth_occupancy"]) for r in monthly]
    peak_i = max(range(12), key=lambda i: occ[i])

    # 1. waiting time by weekly occupancy band
    def draw_bands(x, y, w, h):
        return k.columns(x, y + 6, w, h - 6, [b["band"] for b in bands], [b["avg_hours_to_berth"] for b in bands],
                         ["s1"] * (len(bands) - 1) + ["s2"], fmt=lambda v: f"{v:.1f} h",
                         yfmt=lambda v: f"{v:g} h", sub=[f"{b['weeks']} weeks" for b in bands], thickness=64)

    # 2. monthly berth occupancy
    def draw_occ(x, y, w, h):
        return k.lines(x, y, w, h, MONTHS, [k.Series("Berth occupancy", [v * 100 for v in occ], "s1", area=True)],
                       ymin=40, ymax=90, yfmt=lambda v: f"{v:g}%", tip_fmt=lambda v: f"{v:.1f}%",
                       refs=[(80, "80% busy")], right=70, left=44)

    # 3. yard fill through the year
    days = [date.fromisoformat(r["date"]) for r in yard]
    actual = [float(r["teu_in_yard"]) / YARD_CAPACITY_TEU * 100 for r in yard]
    scen = [float(r["teu_in_yard_rail_scenario"]) / YARD_CAPACITY_TEU * 100 for r in yard]
    xl = [MONTHS[d.month - 1] if d.day == 1 else "" for d in days]

    def draw_yard(x, y, w, h):
        return k.lines(x, y, w, h, xl,
                       [k.Series("Rail scenario", scen, "s2", end_label=f"{scen[-1]:.0f}%"),
                        k.Series("Actual", actual, "s1", end_label=f"{actual[-1]:.0f}%")],
                       ymin=0, ymax=105, yfmt=lambda v: f"{v:g}%", tip_fmt=lambda v: f"{v:.0f}% full",
                       refs=[(100, "Capacity"), (85, "Congested above 85%")], right=60, ref_labels="start")

    # 4. wait by vessel class
    def draw_class(x, y, w, h):
        rows = [{"label": r["vessel_class"], "value": float(r["avg_hours_to_berth"]),
                 "cls": "s2" if r["vessel_class"] == "Neo-Panamax" else "s1",
                 "note": f"{r['vessel_calls']} calls"} for r in vclass]
        return k.hbars(x, y, w, h, rows, fmt=lambda v: f"{v:.1f} h", label_w=120)

    # 5. share of boxes against share of yard space
    cats = ["Rail boxes", "Customs holds"]
    boxes = [f["rail_share_boxes"] * 100, f["customs_hold_share_boxes"] * 100]
    space = [f["rail_share_yard_teu_days"] * 100, f["customs_hold_share_yard_teu_days"] * 100]

    def draw_share(x, y, w, h):
        return k.grouped_hbars(x, y, w, h, cats, [("Share of import boxes", "s1", boxes),
                                                  ("Share of yard space used", "s2", space)],
                               xmax=40, fmt=lambda v: f"{v:.0f}%", label_w=120, thickness=22)

    # 6. schedule reliability
    rel = sorted(lines_rel, key=lambda r: float(r["on_time_within_24h"]))

    def draw_rel(x, y, w, h):
        rows = [{"label": r["line"], "value": float(r["on_time_within_24h"]) * 100,
                 "cls": "s2" if float(r["on_time_within_24h"]) < 0.75 else "s1",
                 "note": f"{r['avg_hours_late']} h late on average"} for r in rel]
        return k.hbars(x, y, w, h, rows, xmax=110, fmt=lambda v: f"{v:.0f}%", label_w=70)

    # 7. crane productivity
    prod = [float(r["moves_per_crane_hour"]) for r in monthly]

    def draw_prod(x, y, w, h):
        return k.lines(x, y, w, h, MONTHS, [k.Series("Moves per crane-hour", prod, "s1")],
                       ymin=18, ymax=24, yfmt=lambda v: f"{v:g}", tip_fmt=lambda v: f"{v:.1f} moves",
                       bands=[(5, 7, "Winter wind")], right=24, left=40)

    cards = [
        k.Card("Waiting time rises steeply above 80% occupancy",
               "Average hours from arrival to berth, by how busy the berths were that week",
               draw_bands, height=230,
               data=(["Weekly berth occupancy", "Weeks", "Average hours to berth"],
                     [[b["band"], b["weeks"], f"{b['avg_hours_to_berth']:.1f}"] for b in bands])),
        k.Card("Berth occupancy by month", f"Peaks at {occ[peak_i]:.0%} in {MONTHS[peak_i]}, ahead of the year-end rush",
               draw_occ, height=230,
               data=(["Month", "Berth occupancy", "Avg hours to berth"],
                     [[r["month"], pct(float(r["berth_occupancy"]), 1), r["avg_hours_to_berth"]] for r in monthly])),
        k.Card("Import yard fill, share of the 16,500 TEU capacity",
               f"Actual against a scenario where rail boxes leave as fast as truck boxes: "
               f"{f['days_yard_over_85pct']} congested days fall to {f['days_yard_over_85pct_rail_scenario']}",
               draw_yard, height=240, span=2,
               legend=[("Actual", "s1", "line"), ("Rail boxes cleared like truck boxes", "s2", "line"),
                       ("Capacity and congestion", "", "dash")],
               data=(["Date", "Actual (% full)", "Rail scenario (% full)"],
                     [[r["date"], f"{a:.1f}", f"{b:.1f}"] for r, a, b in zip(yard, actual, scen)])),
        k.Card("Hours waiting to berth, by vessel size",
               "Only two berths take Neo-Panamax ships, so they wait longest",
               draw_class, height=200,
               data=(["Vessel class", "Calls", "Avg hours to berth", "Moves per crane-hour"],
                     [[r["vessel_class"], r["vessel_calls"], r["avg_hours_to_berth"], r["moves_per_crane_hour"]]
                      for r in vclass])),
        k.Card("Rail and customs boxes take more than their share",
               "Share of import boxes against share of yard space they use",
               draw_share, height=200,
               legend=[("Share of boxes", "s1", "rect"), ("Share of yard space", "s2", "rect")],
               data=(["Segment", "Share of boxes", "Share of yard space"],
                     [[c, f"{b:.1f}%", f"{s:.1f}%"] for c, b, s in zip(cats, boxes, space)])),
        k.Card("Arrivals within 24 hours of ETA, by shipping line", "Lines D and F need wider planning buffers",
               draw_rel, height=220,
               data=(["Line", "Calls", "On time within 24 h", "Avg hours late"],
                     [[r["line"], r["vessel_calls"], pct(float(r["on_time_within_24h"])), r["avg_hours_late"]]
                      for r in lines_rel])),
        k.Card("Crane productivity by month", "Moves per crane-hour dip when winter wind stops the cranes",
               draw_prod, height=220,
               data=(["Month", "Moves per crane-hour"], [[r["month"], r["moves_per_crane_hour"]] for r in monthly])),
    ]

    return k.Dashboard(
        title="Port Terminal Operations",
        subtitle="A four-berth container terminal through 2025 · vessel calls, crane moves and every import box",
        chips=["SQL", "Python", "Queue analysis", "Scenario model", "pytest + CI", "Synthetic data"],
        kpis=[
            ("Vessel calls", f"{f['vessel_calls']:,}", f"{f['moves'] / 1e6:.2f} million crane moves"),
            ("Berth occupancy", pct(f["avg_berth_occupancy"]), f"peaking at {occ[peak_i]:.0%} in November"),
            ("Average wait to berth", f"{avg_wait:.1f} h", f"{f['total_vessel_hours_to_berth']:,.0f} ship-hours at anchor"),
            ("Peak yard fill", pct(f["peak_yard_utilisation"]), "on 31 December"),
        ],
        hero_value=f"{ratio:.1f}x",
        hero_text=(f"longer waits at anchor once the berths are 80% busy: {bands[-1]['avg_hours_to_berth']:.1f} hours "
                   f"against {bands[0]['avg_hours_to_berth']:.1f} hours in quiet weeks. Waiting time is not linear."),
        cards=cards,
        actions=[
            "Plan berth windows to keep weekly occupancy under 80%, agreeing fixed windows with the busiest lines before the peak.",
            "Look at extending a third berth to take Neo-Panamax ships.",
            "Work with the rail operator on more December slots: rail dwell is the biggest lever on yard space.",
            "Share the reliability table with Lines D and F and plan their calls with wider buffers.",
        ],
        footer=("Synthetic data generated with a fixed seed; the terminal, lines and containers are fictional. "
                "Built from reports/ by src/port_ops/dashboard.py."),
    )


def build(reports: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    dash = build_dashboard(reports)
    (out_dir / "dashboard.svg").write_text(dash.svg(), encoding="utf-8")
    (out_dir / "index.html").write_text(dash.html(REPO_URL), encoding="utf-8")
    return out_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", default=ROOT / "reports", type=Path)
    parser.add_argument("--out", default=ROOT / "docs", type=Path)
    args = parser.parse_args(argv)
    print("Wrote", build(args.reports, args.out))


if __name__ == "__main__":
    main()
