import pandas as pd

from port_ops import generate_data as g


def test_reproducible():
    a = g.generate(seed=3)
    b = g.generate(seed=3)
    for x, y in zip(a, b):
        pd.testing.assert_frame_equal(x, y)


def test_berths_are_never_double_booked():
    _, calls, _ = g.generate(seed=3)
    for _, grp in calls.sort_values("berth_start").groupby("berth_id"):
        next_start = grp["berth_start"].shift(-1)
        assert (grp["atd"].iloc[:-1] <= next_start.iloc[:-1]).all()


def test_vessels_only_use_berths_that_fit():
    _, calls, _ = g.generate(seed=3)
    rank = {c: i for i, c in enumerate(g.CLASS_NAMES)}
    fits = calls.apply(lambda r: rank[r["vessel_class"]] <= g.BERTHS[r["berth_id"]], axis=1)
    assert fits.all()


def test_event_order_is_logical():
    _, calls, boxes = g.generate(seed=3)
    assert (calls["berth_start"] >= calls["ata"]).all()
    assert (calls["ops_start"] >= calls["berth_start"]).all()
    assert (calls["ops_end"] > calls["ops_start"]).all()
    assert (calls["atd"] > calls["ops_end"]).all()
    assert (boxes["gate_out_at"] > boxes["discharged_at"]).all()
    assert set(boxes["call_id"]) <= set(calls["call_id"])
