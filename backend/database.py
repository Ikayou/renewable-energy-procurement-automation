import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def connect():
    return psycopg.connect(
        os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=5
    )


def initialize():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(4405402)")
        db.execute(Path(__file__).with_name("schema.sql").read_text())


def save_run(db, run_id, status, products, failures):
    db.execute(
        "INSERT INTO scrape_runs (id, status, failures) VALUES (%s, %s, %s)",
        (run_id, status, Jsonb(failures)),
    )
    with db.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO price_snapshots
                (run_id, supplier, model_number, currency, observed_at, product)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            [
                (run_id, p["supplier"], p["model_number"], p["currency"],
                 p["scraped_at"], Jsonb(p))
                for p in products
            ],
        )


def latest_products_for_models(db, model_numbers):
    rows = db.execute(
        """
        SELECT DISTINCT ON (model_number, supplier, currency) product
        FROM price_snapshots WHERE model_number = ANY(%s)
        ORDER BY model_number, supplier, currency, observed_at DESC, run_id DESC
        """,
        (model_numbers,),
    ).fetchall()
    return [row["product"] for row in rows]


def latest_products(model_number):
    with connect() as db:
        return latest_products_for_models(db, [model_number])


def historical_products_for_models(db, model_numbers, since):
    rows = db.execute(
        """
        SELECT product FROM price_snapshots
        WHERE model_number = ANY(%s) AND observed_at >= %s
        ORDER BY observed_at DESC, supplier, run_id DESC
        """,
        (model_numbers, since),
    ).fetchall()
    return [row["product"] for row in rows]


def historical_products(model_number, since):
    with connect() as db:
        rows = db.execute(
            """
            SELECT product FROM price_snapshots
            WHERE model_number = %s AND observed_at >= %s
            ORDER BY observed_at DESC, supplier, run_id DESC
            """,
            (model_number, since),
        ).fetchall()
    return [row["product"] for row in rows]


def latest_run():
    with connect() as db:
        return db.execute(
            """
            SELECT id AS run_id, status, failures, finished_at
            FROM scrape_runs ORDER BY finished_at DESC, id DESC LIMIT 1
            """
        ).fetchone()
