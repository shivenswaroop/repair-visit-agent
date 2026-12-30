from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import POSTGRES, VISIT_DATE


class PostgresStore:
    def connect(self) -> psycopg.Connection:
        return psycopg.connect(**POSTGRES, row_factory=dict_row)

    @contextmanager
    def cursor(self) -> Iterator[psycopg.Cursor]:
        with self.connect() as conn:
            with conn.cursor() as cur:
                yield cur
            conn.commit()

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        with self.cursor() as cur:
            cur.execute(sql, params)

    def reset_and_seed(self, seed: dict[str, Any]) -> None:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    TRUNCATE schedule, call_responses, waiting_list, visits, customers, technicians
                    RESTART IDENTITY CASCADE
                    """
                )
                for tech in seed["technicians"]:
                    cur.execute(
                        "INSERT INTO technicians (id, name, phone, skills) VALUES (%s, %s, %s, %s)",
                        (tech["id"], tech["name"], tech["phone"], tech["skills"]),
                    )
                for customer in seed["customers"]:
                    cur.execute(
                        """
                        INSERT INTO customers (id, name, phone, language, address, do_not_call)
                        VALUES (%s, %s, %s, %s, %s, FALSE)
                        """,
                        (
                            customer["id"],
                            customer["name"],
                            customer["phone"],
                            customer["language"],
                            customer["address"],
                        ),
                    )
                for visit in seed["visits"]:
                    cur.execute(
                        """
                        INSERT INTO visits (
                            id, customer_id, technician_id, visit_date, slot, appliance, status, confirmation_status
                        ) VALUES (%s, %s, %s, %s, %s, %s, 'booked', 'pending')
                        """,
                        (
                            visit["id"],
                            visit["customer_id"],
                            visit["technician_id"],
                            seed["visit_date"],
                            visit["slot"],
                            visit["appliance"],
                        ),
                    )
                for item in seed["waiting_list"]:
                    cur.execute(
                        """
                        INSERT INTO waiting_list (id, customer_id, preferred_slot, appliance, priority, status)
                        VALUES (%s, %s, %s, %s, %s, 'waiting')
                        """,
                        (
                            item["id"],
                            item["customer_id"],
                            item["preferred_slot"],
                            item["appliance"],
                            item["priority"],
                        ),
                    )
            conn.commit()

    def get_visit(self, visit_id: str) -> dict[str, Any] | None:
        return self.fetch_one(
            """
            SELECT v.*, c.name AS customer_name, c.phone, c.language, c.address, c.do_not_call,
                   t.name AS technician_name
            FROM visits v
            JOIN customers c ON c.id = v.customer_id
            LEFT JOIN technicians t ON t.id = v.technician_id
            WHERE v.id = %s
            """,
            (visit_id,),
        )

    def list_visits(self) -> list[dict[str, Any]]:
        return self.fetch_all(
            """
            SELECT v.*, c.name AS customer_name, c.phone, t.name AS technician_name
            FROM visits v
            JOIN customers c ON c.id = v.customer_id
            LEFT JOIN technicians t ON t.id = v.technician_id
            WHERE v.visit_date = %s
            ORDER BY v.id
            """,
            (VISIT_DATE,),
        )

    def save_call_response(
        self,
        visit_id: str | None,
        customer_id: str,
        raw_input: str | None,
        dtmf: str | None,
        outcome: str,
        agent_message: str,
    ) -> None:
        self.execute(
            """
            INSERT INTO call_responses (visit_id, customer_id, raw_input, dtmf, outcome, agent_message)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (visit_id, customer_id, raw_input, dtmf, outcome, agent_message),
        )

    def update_visit(self, visit_id: str, **fields: Any) -> None:
        if not fields:
            return
        assignments = ", ".join(f"{key} = %s" for key in fields)
        values = tuple(fields.values()) + (visit_id,)
        self.execute(f"UPDATE visits SET {assignments} WHERE id = %s", values)

    def set_do_not_call(self, customer_id: str) -> None:
        self.execute("UPDATE customers SET do_not_call = TRUE WHERE id = %s", (customer_id,))

    def occupied_slots(self) -> set[tuple[str, str]]:
        rows = self.fetch_all(
            """
            SELECT technician_id, slot FROM visits
            WHERE visit_date = %s AND status IN ('booked', 'confirmed', 'rescheduled')
              AND confirmation_status <> 'cancelled'
            """,
            (VISIT_DATE,),
        )
        return {(row["technician_id"], row["slot"]) for row in rows if row["technician_id"]}

    def slot_taken(self, technician_id: str, slot: str, ignore_visit_id: str | None = None) -> bool:
        if ignore_visit_id:
            row = self.fetch_one(
                """
                SELECT id FROM visits
                WHERE visit_date = %s AND technician_id = %s AND slot = %s
                  AND confirmation_status <> 'cancelled'
                  AND status <> 'cancelled'
                  AND id <> %s
                """,
                (VISIT_DATE, technician_id, slot, ignore_visit_id),
            )
        else:
            row = self.fetch_one(
                """
                SELECT id FROM visits
                WHERE visit_date = %s AND technician_id = %s AND slot = %s
                  AND confirmation_status <> 'cancelled'
                  AND status <> 'cancelled'
                """,
                (VISIT_DATE, technician_id, slot),
            )
        return row is not None

    def free_slots(self) -> list[dict[str, Any]]:
        techs = self.fetch_all("SELECT id, name FROM technicians ORDER BY id")
        taken = self.occupied_slots()
        free: list[dict[str, Any]] = []
        from app.config import SLOTS

        for tech in techs:
            for slot in SLOTS:
                if (tech["id"], slot) not in taken:
                    free.append({"technician_id": tech["id"], "technician_name": tech["name"], "slot": slot})
        return free

    def waiting_customers(self) -> list[dict[str, Any]]:
        return self.fetch_all(
            """
            SELECT w.*, c.name AS customer_name, c.phone, c.address
            FROM waiting_list w
            JOIN customers c ON c.id = w.customer_id
            WHERE w.status = 'waiting'
            ORDER BY w.priority, w.id
            """
        )

    def mark_waiting_assigned(self, waiting_id: str) -> None:
        self.execute("UPDATE waiting_list SET status = 'assigned' WHERE id = %s", (waiting_id,))

    def insert_visit_from_waitlist(
        self,
        visit_id: str,
        customer_id: str,
        technician_id: str,
        slot: str,
        appliance: str,
    ) -> None:
        self.execute(
            """
            INSERT INTO visits (
                id, customer_id, technician_id, visit_date, slot, appliance, status, confirmation_status
            ) VALUES (%s, %s, %s, %s, %s, %s, 'booked', 'waitlist_assigned')
            """,
            (visit_id, customer_id, technician_id, VISIT_DATE, slot, appliance),
        )

    def rebuild_schedule(self, rows: list[dict[str, Any]]) -> None:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM schedule WHERE visit_date = %s", (VISIT_DATE,))
                for row in rows:
                    cur.execute(
                        """
                        INSERT INTO schedule (visit_id, technician_id, visit_date, slot, source, reason)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            row["visit_id"],
                            row["technician_id"],
                            VISIT_DATE,
                            row["slot"],
                            row["source"],
                            row["reason"],
                        ),
                    )
            conn.commit()

    def tomorrow_schedule(self) -> list[dict[str, Any]]:
        return self.fetch_all(
            """
            SELECT t.name AS technician, s.slot, c.name AS customer, c.phone, v.appliance,
                   v.confirmation_status, s.source, s.reason
            FROM schedule s
            JOIN technicians t ON t.id = s.technician_id
            JOIN visits v ON v.id = s.visit_id
            JOIN customers c ON c.id = v.customer_id
            WHERE s.visit_date = %s
            ORDER BY t.name, s.slot
            """,
            (VISIT_DATE,),
        )

    def dashboard(self) -> dict[str, Any]:
        return {
            "technicians": self.fetch_all("SELECT * FROM technicians ORDER BY id"),
            "visits": self.list_visits(),
            "waiting_list": self.waiting_customers(),
            "call_responses": self.fetch_all(
                "SELECT * FROM call_responses ORDER BY id DESC LIMIT 50"
            ),
            "schedule": self.tomorrow_schedule(),
            "customers": self.fetch_all("SELECT * FROM customers ORDER BY id"),
        }
