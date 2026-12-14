"""Python analysis that is awkward in SQL: queueing, yard inventory and scenarios."""
from __future__ import annotations

import numpy as np
import pandas as pd

OCCUPANCY_BANDS = [0, 0.6, 0.7, 0.8, 1.01]
OCCUPANCY_LABELS = ["Under 60%", "60 to 70%", "70 to 80%", "80% and over"]


def berth_hours_in_window(calls: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> float:
    """Hours vessels spent alongside a berth inside [start, end), clipping calls at the edges."""
    s = calls["berth_start"].clip(lower=start)
    e = calls["atd"].clip(upper=end)
    return float(((e - s) / pd.Timedelta(hours=1)).clip(lower=0).sum())


def weekly_queue(calls: pd.DataFrame, n_berths: int) -> pd.DataFrame:
    """Berth occupancy and average time to berth for each full week (Monday to Sunday).

    Occupancy counts only the berth hours that fall inside the week. Waiting time
    is the average for vessels that arrived that week.
    """
    c = calls.assign(
        week=calls["ata"].dt.to_period("W-SUN").dt.start_time,
        hours_to_berth=(calls["berth_start"] - calls["ata"]) / pd.Timedelta(hours=1),
    )
    w = c.groupby("week").agg(calls=("call_id", "size"), avg_hours_to_berth=("hours_to_berth", "mean"))
    w = w.iloc[1:-1]  # drop part weeks at either end of the year
    w["occupancy"] = [
        berth_hours_in_window(calls, wk, wk + pd.Timedelta(days=7)) / (n_berths * 7 * 24)
        for wk in w.index
    ]
    w["band"] = pd.cut(w["occupancy"], OCCUPANCY_BANDS, labels=OCCUPANCY_LABELS, right=False)
    return w.reset_index()


def wait_by_band(weekly: pd.DataFrame) -> pd.DataFrame:
    return (
        weekly.groupby("band", observed=True)
        .agg(weeks=("week", "size"), avg_hours_to_berth=("avg_hours_to_berth", "mean"))
        .reset_index()
    )


def yard_inventory(boxes: pd.DataFrame, dwell_scale: pd.Series | None = None) -> pd.Series:
    """TEU sitting in the import yard at the end of each day.

    `dwell_scale` lets a scenario shorten dwell for some boxes (1.0 = unchanged).
    """
    teu = boxes["size_ft"] / 20
    gate_out = boxes["gate_out_at"]
    if dwell_scale is not None:
        dwell = boxes["gate_out_at"] - boxes["discharged_at"]
        gate_out = boxes["discharged_at"] + dwell * dwell_scale
    days = pd.date_range("2025-01-01", "2025-12-31", freq="D") + pd.Timedelta(hours=23, minutes=59)
    ins = np.searchsorted(np.sort(boxes["discharged_at"].to_numpy()), days.to_numpy(), side="right")
    order_in = np.argsort(boxes["discharged_at"].to_numpy())
    order_out = np.argsort(gate_out.to_numpy())
    cum_in = np.concatenate([[0], np.cumsum(teu.to_numpy()[order_in])])
    cum_out = np.concatenate([[0], np.cumsum(teu.to_numpy()[order_out])])
    outs = np.searchsorted(np.sort(gate_out.to_numpy()), days.to_numpy(), side="right")
    inventory = cum_in[ins] - cum_out[outs]
    return pd.Series(inventory, index=days.normalize(), name="teu_in_yard")


def dwell_days(boxes: pd.DataFrame) -> pd.Series:
    return (boxes["gate_out_at"] - boxes["discharged_at"]) / pd.Timedelta(days=1)


def rail_scenario_scale(boxes: pd.DataFrame) -> pd.Series:
    """Scale rail dwell so rail boxes leave as fast as truck boxes of the same kind.

    The ratio is worked out per cargo type and customs status, so customs
    holds are left in place; only the extra wait for a rail slot goes.
    """
    keys = ["cargo_type", "customs_hold"]
    df = boxes[["inland_mode", *keys]].assign(d=dwell_days(boxes))
    med = df.groupby(["inland_mode", *keys])["d"].median()
    ratio = (med.xs("Truck", level="inland_mode") / med.xs("Rail", level="inland_mode"))
    ratio = ratio.rename("ratio").reset_index()
    merged = df[keys].merge(ratio, on=keys, how="left")
    scale = np.where(df["inland_mode"].to_numpy() == "Rail", merged["ratio"].to_numpy(), 1.0)
    return pd.Series(scale, index=boxes.index)
