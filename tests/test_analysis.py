import pandas as pd
import pytest

from port_ops import analysis as a


def _boxes():
    return pd.DataFrame(
        {
            "size_ft": [20, 40, 20, 40],
            "cargo_type": ["Dry"] * 4,
            "customs_hold": [False] * 4,
            "inland_mode": ["Truck", "Truck", "Rail", "Rail"],
            "discharged_at": pd.to_datetime(["2025-03-01 10:00"] * 4),
            "gate_out_at": pd.to_datetime(
                ["2025-03-02 10:00", "2025-03-04 10:00", "2025-03-05 10:00", "2025-03-09 10:00"]
            ),
        }
    )


def test_yard_inventory_counts_teu_on_hand():
    inv = a.yard_inventory(_boxes())
    assert inv.loc["2025-02-28"] == 0
    assert inv.loc["2025-03-01"] == 6       # 1 + 2 + 1 + 2 TEU
    assert inv.loc["2025-03-02"] == 5       # the 20ft truck box has left
    assert inv.loc["2025-03-10"] == 0


def test_rail_scenario_only_changes_rail_boxes():
    boxes = _boxes()
    scale = a.rail_scenario_scale(boxes)
    assert scale[boxes["inland_mode"] == "Truck"].eq(1.0).all()
    # truck median dwell 2 days, rail median 6 days, so rail dwell is cut to a third
    assert scale[boxes["inland_mode"] == "Rail"].iloc[0] == pytest.approx(2 / 6)


def test_berth_hours_are_clipped_to_the_window():
    calls = pd.DataFrame(
        {
            "berth_start": pd.to_datetime(["2025-01-06 20:00", "2025-01-08 00:00"]),
            "atd": pd.to_datetime(["2025-01-07 04:00", "2025-01-08 10:00"]),
        }
    )
    hours = a.berth_hours_in_window(calls, pd.Timestamp("2025-01-07"), pd.Timestamp("2025-01-14"))
    assert hours == 4 + 10


def test_wait_bands_cover_every_week():
    weekly = pd.DataFrame(
        {
            "week": pd.date_range("2025-01-06", periods=4, freq="W-MON"),
            "avg_hours_to_berth": [2.0, 4.0, 8.0, 16.0],
            "occupancy": [0.5, 0.65, 0.75, 0.9],
        }
    )
    weekly["band"] = pd.cut(weekly["occupancy"], a.OCCUPANCY_BANDS, labels=a.OCCUPANCY_LABELS, right=False)
    bands = a.wait_by_band(weekly)
    assert bands["weeks"].sum() == 4
    assert bands["avg_hours_to_berth"].tolist() == [2.0, 4.0, 8.0, 16.0]
