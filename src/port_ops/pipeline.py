"""Run the whole analysis: SQL KPIs, queueing, yard inventory, scenario, charts and report.

Usage:
    python -m port_ops.pipeline
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from . import analysis, dashboard, db  # noqa: E402
from .generate_data import YARD_CAPACITY_TEU  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BLUE, ORANGE, GREEN, GREY = "#2a6f97", "#e07a5f", "#81b29a", "#9a9a9a"
WARMUP_END = pd.Timestamp("2025-01-21")  # the yard starts empty on 1 January


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def chart_monthly(monthly, path):
    fig, ax = plt.subplots(figsize=(8, 4))
    x = pd.to_datetime(monthly["month"]).dt.strftime("%b")
    ax.bar(x, monthly["berth_occupancy"] * 100, color=BLUE, label="Berth occupancy (%)")
    ax.set_ylabel("Berth occupancy (%)")
    ax.set_ylim(0, 100)
    ax2 = ax.twinx()
    ax2.plot(x, monthly["avg_hours_to_berth"], color=ORANGE, marker="o", label="Hours from arrival to berth")
    ax2.set_ylabel("Average hours from arrival to berth")
    ax2.set_ylim(0, monthly["avg_hours_to_berth"].max() * 1.3)
    ax.set_title("Berth occupancy and waiting time by month, 2025")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, fontsize=8, loc="upper left")
    ax.spines[["top"]].set_visible(False)
    ax2.spines[["top"]].set_visible(False)
    _save(fig, path)


def chart_queue(weekly, bands, path):
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.scatter(weekly["occupancy"] * 100, weekly["avg_hours_to_berth"], color=BLUE, alpha=0.7,
               label="One week")
    mids = [55, 65, 75, 85]
    ax.plot(mids[: len(bands)], bands["avg_hours_to_berth"], color=ORANGE, marker="s",
            label="Average for the band")
    ax.set_xlabel("Weekly berth occupancy (%)")
    ax.set_ylabel("Average hours from arrival to berth")
    ax.set_title("Waiting time climbs steeply once berths pass 80% occupancy")
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def chart_yard(base, scenario, path):
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(base.index, base / YARD_CAPACITY_TEU * 100, color=BLUE, lw=1.2, label="Actual")
    ax.plot(scenario.index, scenario / YARD_CAPACITY_TEU * 100, color=GREEN, lw=1.2,
            label="If rail boxes left as fast as truck boxes")
    ax.axhline(85, color=ORANGE, ls="--", lw=1, label="85% (congestion level)")
    ax.set_ylabel("Import yard utilisation (%)")
    ax.set_ylim(0, 110)
    ax.set_title("Import yard utilisation, end of each day")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def chart_dwell(dwell_seg, path):
    d = dwell_seg.head(6).iloc[::-1]
    labels = d["cargo_type"] + ", " + d["inland_mode"] + ", " + d["customs"].str.lower()
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.barh(labels, d["share_of_yard_teu_days"] * 100, color=BLUE)
    for y, (share, days) in enumerate(zip(d["share_of_yard_teu_days"], d["avg_dwell_days"])):
        ax.text(share * 100 + 0.5, y, f"{days:.1f} days avg", va="center", fontsize=8)
    ax.set_xlabel("Share of yard space used over the year (% of TEU-days)")
    ax.set_xlim(0, d["share_of_yard_teu_days"].max() * 125)
    ax.set_title("Who uses the import yard")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def _img(path):
    return f'<img src="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}" style="max-width:100%">'


def write_html(path, findings, tables, figures):
    style = ("body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#222}"
             "table{border-collapse:collapse;font-size:13px;margin:1rem 0}"
             "td,th{border:1px solid #ddd;padding:4px 8px;text-align:right}th{background:#f4f4f4}"
             "td:first-child,th:first-child{text-align:left}")
    parts = ["<html><head><meta charset='utf-8'><title>Container terminal operations report</title>"
             f"<style>{style}</style></head><body><h1>Container terminal operations report</h1>",
             "<p>Four berths, 2025. Synthetic data.</p><h2>Key findings</h2><ul>"]
    parts += [f"<li>{h}</li>" for h in findings["headlines"]] + ["</ul>"]
    parts += [_img(f) for f in figures]
    for title, df in tables.items():
        parts += [f"<h2>{title}</h2>", df.to_html(index=False, float_format=lambda x: f"{x:,.3f}")]
    parts.append("</body></html>")
    path.write_text("\n".join(parts))


def run(data_dir: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(exist_ok=True)

    t = db.load_tables(data_dir)
    con = db.connect(t)
    monthly = db.run_sql(con, "01_monthly_kpis.sql")
    by_class = db.run_sql(con, "02_vessel_class_kpis.sql")
    berths = db.run_sql(con, "03_berth_utilisation.sql")
    dwell_seg = db.run_sql(con, "04_dwell_by_segment.sql")
    reliability = db.run_sql(con, "05_schedule_reliability.sql")

    calls, boxes = t["vessel_calls"], t["import_containers"]
    weekly = analysis.weekly_queue(calls, len(t["berths"]))
    bands = analysis.wait_by_band(weekly)

    base = analysis.yard_inventory(boxes)
    scen = analysis.yard_inventory(boxes, analysis.rail_scenario_scale(boxes))
    base, scen = base[base.index >= WARMUP_END], scen[scen.index >= WARMUP_END]
    cong = 0.85 * YARD_CAPACITY_TEU
    days_congested = int((base > cong).sum())
    days_congested_scen = int((scen > cong).sum())
    peak_day = base.idxmax()

    dwell = analysis.dwell_days(boxes)
    held = boxes["customs_hold"]
    teu = boxes["size_ft"] / 20
    held_share_boxes = float(held.mean())
    held_share_yard = float((teu * dwell)[held].sum() / (teu * dwell).sum())
    rail = boxes["inland_mode"] == "Rail"
    rail_share_boxes = float(rail.mean())
    rail_share_yard = float((teu * dwell)[rail].sum() / (teu * dwell).sum())
    over_free = float((dwell > 3).mean())

    calls_ = calls.assign(
        hours_to_berth=(calls["berth_start"] - calls["ata"]) / pd.Timedelta(hours=1))
    total_wait = float(calls_["hours_to_berth"].sum())
    busy_weeks = weekly[weekly["band"] == "80% and over"]
    neo = by_class.set_index("vessel_class")
    other_wait = calls_.loc[calls_["vessel_class"] != "Neo-Panamax", "hours_to_berth"].mean()
    weather_months = monthly.set_index("month")
    winter = weather_months.loc[["2025-06", "2025-07", "2025-08"], "moves_per_crane_hour"].mean()
    rest = weather_months.drop(["2025-06", "2025-07", "2025-08"])["moves_per_crane_hour"].mean()
    worst_line = reliability.iloc[0]
    best_line = reliability.iloc[-1]
    low_band = bands.iloc[0]
    high_band = bands.iloc[-1]

    headlines = [
        f"The terminal handled {len(calls):,} vessel calls and {int(monthly['moves'].sum()):,} crane moves. "
        f"Berths were {monthly['berth_occupancy'].mean():.0%} occupied on average, peaking at "
        f"{monthly['berth_occupancy'].max():.0%} in {pd.to_datetime(monthly.loc[monthly['berth_occupancy'].idxmax(), 'month']).strftime('%B')}.",
        f"Waiting time is not linear. In weeks under 60% occupancy vessels waited "
        f"{low_band['avg_hours_to_berth']:.1f} hours from arrival to berth; in weeks at 80% and over they waited "
        f"{high_band['avg_hours_to_berth']:.1f} hours, {high_band['avg_hours_to_berth'] / low_band['avg_hours_to_berth']:.1f} times as long. "
        f"Those {len(busy_weeks)} busy weeks hold {busy_weeks['calls'].sum() / weekly['calls'].sum():.0%} of calls.",
        f"Neo-Panamax vessels waited {neo.loc['Neo-Panamax', 'avg_hours_to_berth']:.1f} hours on average against "
        f"{other_wait:.1f} hours for smaller ships, because only berths B1 and B2 can take them.",
        f"Crane productivity fell to {winter:.1f} moves per crane-hour in June to August, against {rest:.1f} in "
        f"the rest of the year, as winter wind stopped the cranes.",
        f"{worst_line['line']} arrived within 24 hours of its ETA on {worst_line['on_time_within_24h']:.0%} of calls, "
        f"against {best_line['on_time_within_24h']:.0%} for {best_line['line']}.",
        f"{over_free:.0%} of import boxes stayed beyond the 3 free storage days. Rail boxes are {rail_share_boxes:.0%} "
        f"of imports but use {rail_share_yard:.0%} of yard space; customs holds are {held_share_boxes:.0%} of boxes "
        f"and use {held_share_yard:.0%}.",
        f"The import yard was above 85% full on {days_congested} days, peaking at "
        f"{base.max() / YARD_CAPACITY_TEU:.0%} on {peak_day:%d %B}. If rail boxes left as fast as truck boxes, "
        f"that would drop to {days_congested_scen} day{'s' if days_congested_scen != 1 else ''} and a peak of "
        f"{scen.max() / YARD_CAPACITY_TEU:.0%}.",
    ]
    findings = {
        "vessel_calls": int(len(calls)),
        "moves": int(monthly["moves"].sum()),
        "avg_berth_occupancy": round(float(monthly["berth_occupancy"].mean()), 4),
        "wait_by_occupancy_band": bands.assign(band=bands["band"].astype(str)).round(2).to_dict("records"),
        "total_vessel_hours_to_berth": round(total_wait, 0),
        "share_boxes_over_free_days": round(over_free, 4),
        "rail_share_boxes": round(rail_share_boxes, 4),
        "rail_share_yard_teu_days": round(rail_share_yard, 4),
        "customs_hold_share_boxes": round(held_share_boxes, 4),
        "customs_hold_share_yard_teu_days": round(held_share_yard, 4),
        "days_yard_over_85pct": days_congested,
        "days_yard_over_85pct_rail_scenario": days_congested_scen,
        "peak_yard_utilisation": round(float(base.max() / YARD_CAPACITY_TEU), 4),
        "peak_yard_utilisation_rail_scenario": round(float(scen.max() / YARD_CAPACITY_TEU), 4),
        "headlines": headlines,
    }

    figures = [fig_dir / n for n in ["monthly_occupancy.png", "waiting_vs_occupancy.png",
                                     "yard_utilisation.png", "yard_space_by_segment.png"]]
    chart_monthly(monthly, figures[0])
    chart_queue(weekly, bands, figures[1])
    chart_yard(base, scen, figures[2])
    chart_dwell(dwell_seg, figures[3])

    tables = {
        "Monthly KPIs": monthly,
        "KPIs by vessel class": by_class,
        "Berth utilisation": berths,
        "Waiting time by weekly occupancy": bands.assign(band=bands["band"].astype(str)),
        "Dwell time by segment": dwell_seg,
        "Schedule reliability by line": reliability,
    }
    write_html(out_dir / "report.html", findings, tables, figures)
    for name, df in tables.items():
        df.to_csv(out_dir / (name.lower().replace(" ", "_") + ".csv"), index=False)
    pd.DataFrame({"teu_in_yard": base, "teu_in_yard_rail_scenario": scen}).to_csv(
        out_dir / "daily_yard_inventory.csv", index_label="date")
    (out_dir / "findings.json").write_text(json.dumps(findings, indent=2))
    dashboard.build(out_dir, out_dir.parent / "docs")
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=ROOT / "data", type=Path)
    parser.add_argument("--out", default=ROOT / "reports", type=Path)
    args = parser.parse_args(argv)
    for line in run(args.data, args.out)["headlines"]:
        print("-", line)


if __name__ == "__main__":
    main()
