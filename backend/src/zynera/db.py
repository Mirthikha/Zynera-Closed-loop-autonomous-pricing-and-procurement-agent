"""Lightweight SQLite persistence for Zynera simulation state, approvals, and audit logs."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from zynera.settings import get_settings


def _default_db_path() -> Path:
    return get_settings().config_dir.parent / "backend" / "zynera.db"


class ZyneraDB:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path if db_path is not None else _default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sim_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    scenario_id TEXT NOT NULL,
                    state_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tick INTEGER NOT NULL,
                    action_type TEXT NOT NULL,
                    sku_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    reasons_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tick INTEGER NOT NULL,
                    category TEXT NOT NULL,
                    sku_id TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    message TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS invoices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_number TEXT NOT NULL UNIQUE,
                    total_revenue REAL NOT NULL,
                    total_cogs REAL NOT NULL,
                    total_profit REAL NOT NULL,
                    item_count INTEGER NOT NULL,
                    customer_note TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS owner_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    settings_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS invoice_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_id INTEGER NOT NULL,
                    sku_id TEXT NOT NULL,
                    sku_name TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    unit_price REAL NOT NULL,
                    unit_cost REAL NOT NULL,
                    line_revenue REAL NOT NULL,
                    line_cogs REAL NOT NULL,
                    FOREIGN KEY (invoice_id) REFERENCES invoices(id)
                );
                """
            )

    def reset_all(self, scenario_id: str, state: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM approvals")
            conn.execute("DELETE FROM audit_log")
            conn.execute("DELETE FROM invoice_items")
            conn.execute("DELETE FROM invoices")
            conn.execute(
                """
                INSERT INTO sim_state (id, scenario_id, state_json)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    scenario_id = excluded.scenario_id,
                    state_json = excluded.state_json
                """,
                (scenario_id, json.dumps(state)),
            )

    def save_state(self, scenario_id: str, state: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sim_state (id, scenario_id, state_json)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    scenario_id = excluded.scenario_id,
                    state_json = excluded.state_json
                """,
                (scenario_id, json.dumps(state)),
            )

    def load_state(self) -> tuple[str, dict[str, Any]] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT scenario_id, state_json FROM sim_state WHERE id = 1").fetchone()
            if row is None:
                return None
            return row["scenario_id"], json.loads(row["state_json"])

    def add_approval(
        self,
        tick: int,
        action_type: str,
        sku_id: str,
        payload: dict[str, Any],
        reasons: list[dict[str, Any]],
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO approvals (tick, action_type, sku_id, payload_json, reasons_json, status)
                VALUES (?, ?, ?, ?, ?, 'pending')
                """,
                (tick, action_type, sku_id, json.dumps(payload), json.dumps(reasons)),
            )
            return int(cur.lastrowid)

    def list_approvals(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM approvals WHERE status = ? ORDER BY id DESC", (status,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM approvals ORDER BY id DESC").fetchall()
        return [
            {
                "id": row["id"],
                "tick": row["tick"],
                "action_type": row["action_type"],
                "sku_id": row["sku_id"],
                "payload": json.loads(row["payload_json"]),
                "reasons": json.loads(row["reasons_json"]),
                "status": row["status"],
            }
            for row in rows
        ]

    def get_approval(self, approval_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "tick": row["tick"],
            "action_type": row["action_type"],
            "sku_id": row["sku_id"],
            "payload": json.loads(row["payload_json"]),
            "reasons": json.loads(row["reasons_json"]),
            "status": row["status"],
        }

    def update_approval_status(self, approval_id: int, status: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE approvals SET status = ? WHERE id = ?", (status, approval_id))

    def log_audit(
        self,
        tick: int,
        category: str,
        sku_id: str,
        verdict: str,
        message: str,
        details: dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_log (tick, category, sku_id, verdict, message, details_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (tick, category, sku_id, verdict, message, json.dumps(details)),
            )

    def list_audit_logs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            {
                "id": row["id"],
                "tick": row["tick"],
                "category": row["category"],
                "sku_id": row["sku_id"],
                "verdict": row["verdict"],
                "message": row["message"],
                "details": json.loads(row["details_json"]),
            }
            for row in rows
        ]
    def create_invoice(
        self,
        invoice_number: str,
        items: list[dict[str, Any]],
        customer_note: str = "",
    ) -> dict[str, Any]:
        total_revenue = round(sum(item["line_revenue"] for item in items), 2)
        total_cogs = round(sum(item["line_cogs"] for item in items), 2)
        total_profit = round(total_revenue - total_cogs, 2)
        item_count = sum(int(item["quantity"]) for item in items)

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO invoices (
                    invoice_number, total_revenue, total_cogs, total_profit, item_count, customer_note
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (invoice_number, total_revenue, total_cogs, total_profit, item_count, customer_note),
            )
            invoice_id = int(cur.lastrowid)
            for item in items:
                conn.execute(
                    """
                    INSERT INTO invoice_items (
                        invoice_id, sku_id, sku_name, quantity, unit_price, unit_cost, line_revenue, line_cogs
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        invoice_id,
                        item["sku_id"],
                        item["sku_name"],
                        item["quantity"],
                        item["unit_price"],
                        item["unit_cost"],
                        item["line_revenue"],
                        item["line_cogs"],
                    ),
                )

        return {
            "id": invoice_id,
            "invoice_number": invoice_number,
            "total_revenue": total_revenue,
            "total_cogs": total_cogs,
            "total_profit": total_profit,
            "item_count": item_count,
            "customer_note": customer_note,
            "items": items,
        }

    def list_invoices(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._connect() as conn:
            inv_rows = conn.execute(
                "SELECT * FROM invoices ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            result: list[dict[str, Any]] = []
            for row in inv_rows:
                item_rows = conn.execute(
                    "SELECT * FROM invoice_items WHERE invoice_id = ? ORDER BY id ASC",
                    (row["id"],),
                ).fetchall()
                result.append(
                    {
                        "id": row["id"],
                        "invoice_number": row["invoice_number"],
                        "total_revenue": row["total_revenue"],
                        "total_cogs": row["total_cogs"],
                        "total_profit": row["total_profit"],
                        "item_count": row["item_count"],
                        "customer_note": row["customer_note"],
                        "created_at": row["created_at"],
                        "items": [dict(i) for i in item_rows],
                    }
                )
        return result
    def save_owner_settings(self, settings: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO owner_settings (id, settings_json)
                VALUES (1, ?)
                ON CONFLICT(id) DO UPDATE SET
                    settings_json = excluded.settings_json
                """,
                (json.dumps(settings),),
            )

    def load_owner_settings(self) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT settings_json FROM owner_settings WHERE id = 1"
            ).fetchone()
            if row is None:
                return None
            return json.loads(row["settings_json"])