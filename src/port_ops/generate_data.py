"""Generate a synthetic, reproducible year of container terminal data.

The terminal is fictional: four berths, a year of vessel calls (2025) and
every import container landed from those calls. Vessels are berthed first
come, first served, so waiting time at anchor comes out of the queue itself
rather than being typed in.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

YEAR_START = pd.Timestamp("2025-01-01")
YEAR_END = pd.Timestamp("2026-01-01")

# Berth and the largest vessel class it can take (by index in CLASSES)
BERTHS = {"B1": 4, "B2": 4, "B3": 3, "B4": 2}

# class: (share of calls, cranes low/high, mean total moves, base moves per crane-hour)
CLASSES = {
    "Feeder": (0.22, (2, 2), 450, 21.0),
    "Feedermax": (0.24, (2, 3), 850, 22.0),
    "Panamax": (0.26, (3, 4), 1500, 24.0),
    "Post-Panamax": (0.18, (4, 5), 2300, 25.5),
    "Neo-Panamax": (0.10, (5, 6), 3200, 26.5),
}
CLASS_NAMES = list(CLASSES)

# Shipping line: (average hours late against ETA, spread in hours)
LINES = {
    "Line A": (2, 8),
    "Line B": (3, 10),
    "Line C": (6, 14),
    "Line D": (12, 22),
    "Line E": (4, 11),
    "Line F": (8, 18),
}
LINE_NAMES = list(LINES)

# Monthly demand index: busy before the year-end holidays, quiet in January
MONTH_DEMAND = np.array([0.88, 0.94, 1.00, 0.98, 1.00, 0.97, 0.96, 1.00, 1.05, 1.12, 1.15, 1.02])
# Winter storms (June to August) stop cranes for wind
MONTH_WIND_RISK = np.array([0.03, 0.03, 0.04, 0.06, 0.10, 0.18, 0.22, 0.18, 0.09, 0.05, 0.04, 0.03])

CALLS_PER_DAY = 3.05
IMPORT_SHARE_OF_MOVES = 0.32  # import boxes landed here, as a share of all moves
YARD_CAPACITY_TEU = 16_500    # import yard capacity, in TEU


def _arrivals(rng) -> pd.DatetimeIndex:
    """Poisson arrivals whose rate follows the monthly demand index."""
    times = []
    t = YEAR_START
    max_rate = CALLS_PER_DAY * MONTH_DEMAND.max() / 24.0  # per hour
    while True:
        t = t + pd.Timedelta(hours=float(rng.exponential(1 / max_rate)))
        if t >= YEAR_END:
            break
        rate = CALLS_PER_DAY * MONTH_DEMAND[t.month - 1] / 24.0
        if rng.random() < rate / max_rate:  # thinning
            times.append(t.floor("min"))
    return pd.DatetimeIndex(times)


def _night_fraction(start: pd.Timestamp, hours: float) -> float:
    """Share of an operation that falls between 22:00 and 06:00."""
    steps = max(1, int(np.ceil(hours * 4)))
    stamps = start + pd.to_timedelta(np.linspace(0, hours, steps), unit="h")
    hod = stamps.hour
    return float(np.mean((hod >= 22) | (hod < 6)))


def simulate_calls(rng) -> pd.DataFrame:
    arrivals = _arrivals(rng)
    n = len(arrivals)
    share = np.array([CLASSES[c][0] for c in CLASS_NAMES])
    cls_idx = rng.choice(len(CLASS_NAMES), size=n, p=share / share.sum())
    line_idx = rng.integers(0, len(LINE_NAMES), n)
    # Lines publish an ETA; actual arrival at anchorage misses it by hours to days
    bias = np.array([LINES[LINE_NAMES[k]][0] for k in line_idx])
    spread = np.array([LINES[LINE_NAMES[k]][1] for k in line_idx])
    eta_error_h = rng.normal(bias, spread) + np.where(rng.random(n) < 0.08, rng.exponential(30, n), 0)

    berth_free = {b: YEAR_START for b in BERTHS}
    rows = []
    for i in range(n):
        ata = arrivals[i]
        ci = cls_idx[i]
        cname = CLASS_NAMES[ci]
        _, (clo, chi), mean_moves, base_prod = CLASSES[cname]
        able = [b for b, max_c in BERTHS.items() if max_c >= ci]
        # First come, first served: take the berth that frees up first
        berth = min(able, key=lambda b: berth_free[b])
        berth_start = max(ata + pd.Timedelta(hours=1.5), berth_free[berth] + pd.Timedelta(hours=1.0))
        cranes = int(rng.integers(clo, chi + 1))
        moves = int(max(80, rng.normal(mean_moves, mean_moves * 0.22)))
        prod = base_prod * rng.normal(1.0, 0.08)
        est_hours = moves / (cranes * prod)
        ops_start = berth_start + pd.Timedelta(hours=float(rng.uniform(0.7, 1.6)))
        night = _night_fraction(ops_start, est_hours)
        prod *= 1 - 0.14 * night  # night shift runs slower
        ops_hours = moves / (cranes * prod)
        wind_delay = 0.0
        if rng.random() < MONTH_WIND_RISK[ops_start.month - 1] * (1 + ops_hours / 24):
            wind_delay = float(rng.gamma(2.0, 4.0))
        ops_end = ops_start + pd.Timedelta(hours=ops_hours + wind_delay)
        atd = ops_end + pd.Timedelta(hours=float(rng.uniform(1.0, 2.5)))
        berth_free[berth] = atd
        discharge = int(round(moves * rng.uniform(0.45, 0.55)))
        rows.append(
            {
                "call_id": f"C{i + 1:05d}",
                "line": LINE_NAMES[line_idx[i]],
                "vessel_class": cname,
                "eta": (ata - pd.Timedelta(hours=float(eta_error_h[i]))).floor("min"),
                "ata": ata,
                "berth_id": berth,
                "berth_start": berth_start.floor("min"),
                "ops_start": ops_start.floor("min"),
                "ops_end": ops_end.floor("min"),
                "atd": atd.floor("min"),
                "cranes": cranes,
                "moves_discharge": discharge,
                "moves_load": moves - discharge,
                "weather_delay_hours": round(wind_delay, 1),
            }
        )
    return pd.DataFrame(rows)


def simulate_containers(rng, calls: pd.DataFrame) -> pd.DataFrame:
    """Import containers: when each was landed and when it left by truck or rail."""
    moves = (calls["moves_discharge"] + calls["moves_load"]).to_numpy()
    n_import = rng.binomial(moves, IMPORT_SHARE_OF_MOVES)
    call_idx = np.repeat(np.arange(len(calls)), n_import)
    n = len(call_idx)

    ops_start = calls["ops_start"].to_numpy()[call_idx]
    ops_len = (calls["ops_end"] - calls["ops_start"]).to_numpy()[call_idx]
    discharged = ops_start + (ops_len * rng.random(n)).astype("timedelta64[ns]")

    cargo = rng.choice(["Dry", "Reefer", "Hazardous"], size=n, p=[0.84, 0.12, 0.04])
    size = rng.choice([20, 40], size=n, p=[0.38, 0.62])
    rail = rng.random(n) < 0.22
    hold_p = np.where(cargo == "Hazardous", 0.16, 0.07)
    hold = rng.random(n) < hold_p

    median_days = np.where(cargo == "Reefer", 2.0, np.where(cargo == "Hazardous", 2.6, 2.9))
    median_days = np.where(rail, median_days * 1.9, median_days)  # rail slots are scarce
    dwell = rng.lognormal(np.log(median_days), 0.55)
    dwell += np.where(hold, rng.gamma(2.2, 2.3, n), 0.0)
    month = pd.DatetimeIndex(discharged).month.to_numpy()
    dwell *= np.where(month == 12, 1.25, 1.0)  # year-end holiday slowdown
    gate_out = discharged + (dwell * 86400).astype("timedelta64[s]")

    df = pd.DataFrame(
        {
            "container_id": [f"BOX{i:07d}" for i in range(1, n + 1)],
            "call_id": calls["call_id"].to_numpy()[call_idx],
            "size_ft": size,
            "cargo_type": cargo,
            "customs_hold": hold,
            "inland_mode": np.where(rail, "Rail", "Truck"),
            "discharged_at": pd.DatetimeIndex(discharged).floor("min"),
            "gate_out_at": pd.DatetimeIndex(gate_out).floor("min"),
        }
    )
    return df


def generate(seed: int = 2025):
    rng = np.random.default_rng(seed)
    calls = simulate_calls(rng)
    containers = simulate_containers(rng, calls)
    berths = pd.DataFrame(
        {
            "berth_id": list(BERTHS),
            "max_vessel_class": [CLASS_NAMES[c] for c in BERTHS.values()],
        }
    )
    return berths, calls, containers


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="data", type=Path)
    parser.add_argument("--seed", default=2025, type=int)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    berths, calls, containers = generate(args.seed)
    berths.to_csv(args.out / "berths.csv", index=False)
    calls.to_csv(args.out / "vessel_calls.csv", index=False)
    containers.to_csv(args.out / "import_containers.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    print(f"berths: {len(berths)}, vessel calls: {len(calls):,}, import containers: {len(containers):,}")


if __name__ == "__main__":
    main()
