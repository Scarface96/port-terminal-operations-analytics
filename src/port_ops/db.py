"""Load the CSV files into SQLite and run the SQL files in sql/."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = ROOT / "sql"

CALL_TIMES = ["eta", "ata", "berth_start", "ops_start", "ops_end", "atd"]
BOX_TIMES = ["discharged_at", "gate_out_at"]


def load_tables(data_dir: Path) -> dict[str, pd.DataFrame]:
    berths = pd.read_csv(data_dir / "berths.csv")
    calls = pd.read_csv(data_dir / "vessel_calls.csv", parse_dates=CALL_TIMES)
    boxes = pd.read_csv(data_dir / "import_containers.csv.gz", parse_dates=BOX_TIMES)
    return {"berths": berths, "vessel_calls": calls, "import_containers": boxes}


def connect(tables: dict[str, pd.DataFrame]) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    for name, df in tables.items():
        out = df.copy()
        for col in out.select_dtypes(include="datetime").columns:
            out[col] = out[col].dt.strftime("%Y-%m-%d %H:%M:%S")
        out.to_sql(name, con, index=False)
    return con


def run_sql(con: sqlite3.Connection, filename: str) -> pd.DataFrame:
    return pd.read_sql_query((SQL_DIR / filename).read_text(), con)
