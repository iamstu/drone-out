"""DuckDB connection helper with spatial + httpfs extensions configured."""

from __future__ import annotations

from pathlib import Path

import duckdb

from droneout.config import DATA_DIR, DUCKDB_PATH, WORK_DIR


def connect(db_path: Path = DUCKDB_PATH, *, load_httpfs: bool = True) -> duckdb.DuckDBPyConnection:
    """Open the pipeline DuckDB database with spatial (and optionally httpfs) loaded."""
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    ext_dir = DATA_DIR / "ext"
    ext_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(db_path))
    con.execute(f"SET extension_directory = '{ext_dir.as_posix()}';")
    con.execute("INSTALL spatial; LOAD spatial;")
    if load_httpfs:
        con.execute("INSTALL httpfs; LOAD httpfs;")
        con.execute("SET s3_region = 'us-west-2';")
    con.execute("SET geometry_always_xy = true;")
    return con


def table_exists(con: duckdb.DuckDBPyConnection, name: str) -> bool:
    """Return True if a table exists in the main schema."""
    rows = con.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_schema = 'main' AND table_name = ?",
        [name],
    ).fetchall()
    return len(rows) > 0


def table_count(con: duckdb.DuckDBPyConnection, name: str) -> int:
    """Return row count of a table."""
    return int(con.execute(f"SELECT count(*) FROM {name}").fetchall()[0][0])
