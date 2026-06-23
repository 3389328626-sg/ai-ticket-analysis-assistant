from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


class TicketRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def initialize(self) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    status TEXT NOT NULL,
                    employee TEXT NOT NULL,
                    issue_summary TEXT NOT NULL,
                    issue_detail TEXT NOT NULL,
                    resolution TEXT NOT NULL,
                    resolved_at TEXT,
                    resolution_hours REAL NOT NULL,
                    created_date TEXT NOT NULL,
                    created_month TEXT NOT NULL
                )
                """
            )

    def replace_all(self, df: pd.DataFrame) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute("DELETE FROM tickets")
            df.to_sql("tickets", connection, if_exists="append", index=False)

    def fetch_all(self) -> pd.DataFrame:
        with sqlite3.connect(self.db_path) as connection:
            return pd.read_sql_query("SELECT * FROM tickets", connection)

