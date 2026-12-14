import pandas as pd

from port_ops import db


def _tables():
    berths = pd.DataFrame({"berth_id": ["B1", "B2"], "max_vessel_class": ["Neo-Panamax", "Panamax"]})
    t = pd.to_datetime
    calls = pd.DataFrame(
        {
            "call_id": ["C1", "C2"],
            "line": ["Line A", "Line B"],
            "vessel_class": ["Panamax", "Feeder"],
            "eta": t(["2025-02-01 00:00", "2025-02-02 00:00"]),
            "ata": t(["2025-02-01 06:00", "2025-02-04 00:00"]),
            "berth_id": ["B1", "B2"],
            "berth_start": t(["2025-02-01 10:00", "2025-02-04 02:00"]),
            "ops_start": t(["2025-02-01 11:00", "2025-02-04 03:00"]),
            "ops_end": t(["2025-02-01 21:00", "2025-02-04 08:00"]),
            "atd": t(["2025-02-01 22:00", "2025-02-04 10:00"]),
            "cranes": [3, 2],
            "moves_discharge": [300, 100],
            "moves_load": [300, 100],
            "weather_delay_hours": [0.0, 0.0],
        }
    )
    boxes = pd.DataFrame(
        {
            "container_id": ["X1", "X2"],
            "call_id": ["C1", "C1"],
            "size_ft": [20, 40],
            "cargo_type": ["Dry", "Dry"],
            "customs_hold": [False, False],
            "inland_mode": ["Truck", "Truck"],
            "discharged_at": t(["2025-02-01 12:00", "2025-02-01 12:00"]),
            "gate_out_at": t(["2025-02-03 12:00", "2025-02-09 12:00"]),
        }
    )
    return {"berths": berths, "vessel_calls": calls, "import_containers": boxes}


def test_monthly_kpis_match_hand_calculation():
    m = db.run_sql(db.connect(_tables()), "01_monthly_kpis.sql").iloc[0]
    assert m["vessel_calls"] == 2
    assert m["moves"] == 800
    # berth hours 12 + 8 = 20, over 2 berths x 28 days x 24 hours
    assert m["berth_occupancy"] == round(20 / (2 * 28 * 24), 4)
    assert m["avg_hours_to_berth"] == 3.0
    # 800 moves / (3 cranes x 10 h + 2 cranes x 5 h)
    assert m["moves_per_crane_hour"] == 20.0


def test_reliability_counts_arrivals_within_a_day():
    r = db.run_sql(db.connect(_tables()), "05_schedule_reliability.sql").set_index("line")
    assert r.loc["Line A", "on_time_within_24h"] == 1.0
    assert r.loc["Line B", "on_time_within_24h"] == 0.0


def test_dwell_shares_sum_to_one():
    d = db.run_sql(db.connect(_tables()), "04_dwell_by_segment.sql")
    assert abs(d["share_of_yard_teu_days"].sum() - 1) < 1e-9
    assert d.loc[0, "avg_dwell_days"] == 5.0
