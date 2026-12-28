"""Round trip: mariadb-dump -> mdanon -> import, against a MariaDB container.

Needs MARIADB_HOST, MARIADB_PASSWORD and MARIADB_CONTAINER (the container id,
used for ``docker exec`` to run mariadb-dump / mariadb inside it).
"""

from __future__ import annotations

import io
import os
import random
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from mdanon.anonymize import Anonymizer
from mdanon.rules import load_rules

pymysql = pytest.importorskip("pymysql")
pytestmark = pytest.mark.integration

RULES = Path(__file__).parent.parent / "examples" / "rules.yaml"
SECRET = b"roundtrip-secret-0123456789"
SURNAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Võ", "Đỗ"]
NAMES = ["Thị Bích", "Văn Tám", "Ngọc Ánh", "Đức Toàn", "Thu Hương", "Minh Khôi"]

SCHEMA = [
    """CREATE TABLE customers (
        id INT PRIMARY KEY,
        full_name VARCHAR(100) NOT NULL,
        email VARCHAR(120) NOT NULL UNIQUE,
        phone VARCHAR(20),
        cccd CHAR(12) NOT NULL UNIQUE,
        address VARCHAR(255),
        note TEXT
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE orders (
        id INT PRIMARY KEY,
        customer_email VARCHAR(120) NOT NULL,
        contact_phone VARCHAR(20),
        total DECIMAL(10,2) NOT NULL,
        CONSTRAINT fk_orders_customer FOREIGN KEY (customer_email)
          REFERENCES customers (email)
    ) DEFAULT CHARSET=utf8mb4""",
]


def _env() -> tuple[str, str]:
    host, container = os.environ.get("MARIADB_HOST"), os.environ.get("MARIADB_CONTAINER")
    if not host or not container:
        pytest.skip("MARIADB_HOST and MARIADB_CONTAINER not set")
    return container, os.environ.get("MARIADB_PASSWORD", "")


def _connect(database: str | None = None) -> Any:
    return pymysql.connect(
        host=os.environ["MARIADB_HOST"],
        user="root",
        password=os.environ.get("MARIADB_PASSWORD", ""),
        database=database,
        charset="utf8mb4",
        autocommit=True,
    )


def _source_rows() -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]]]:
    rng = random.Random(7)
    customers = []
    for i in range(1, 201):
        name = f"{rng.choice(SURNAMES)} {rng.choice(NAMES)} {i}"
        customers.append(
            (
                i,
                name,
                f"user{i}@source.vn",
                f"09{rng.randrange(10**8):08d}",
                f"0010{i:08d}",
                f"{i} Phố Cũ, Phường Xưa, Hà Nội",
                "ghi chú 'riêng tư'; số " + str(i),
            )
        )
    orders = [
        (n, f"user{rng.randint(1, 200)}@source.vn", f"+84 9{n:02d} 111 222", n * 1.5)
        for n in range(1, 401)
    ]
    return customers, orders


@pytest.fixture(scope="module")
def source() -> Iterator[tuple[list[tuple[Any, ...]], list[tuple[Any, ...]]]]:
    _env()
    customers, orders = _source_rows()
    conn = _connect()
    with conn.cursor() as cur:
        cur.execute("DROP DATABASE IF EXISTS anon_src")
        cur.execute("CREATE DATABASE anon_src CHARACTER SET utf8mb4")
        cur.execute("USE anon_src")
        for ddl in SCHEMA:
            cur.execute(ddl)
        cur.executemany("INSERT INTO customers VALUES (%s,%s,%s,%s,%s,%s,%s)", customers)
        cur.executemany("INSERT INTO orders VALUES (%s,%s,%s,%s)", orders)
    conn.close()
    yield customers, orders


def _docker(container: str, password: str, args: list[str], stdin: str | None = None) -> str:
    result = subprocess.run(
        ["docker", "exec", "-i", "-e", f"MYSQL_PWD={password}", container, *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(f"{args[0]} failed: {result.stderr[-2000:]}")
    return result.stdout


@pytest.mark.parametrize(
    "dump_options",
    [[], ["--skip-extended-insert"], ["--complete-insert"]],
    ids=["extended", "one-row-per-insert", "complete-insert"],
)
def test_round_trip(source: Any, dump_options: list[str]) -> None:
    container, password = _env()
    customers, orders = source
    dump = _docker(
        container,
        password,
        ["mariadb-dump", "-uroot", "--single-transaction", *dump_options, "anon_src"],
    )
    out = io.StringIO()
    stats = Anonymizer(load_rules(RULES), SECRET).process(io.StringIO(dump), out)
    anonymized = out.getvalue()
    assert stats.rows == len(customers) + len(orders)

    for row in customers[:50]:
        for original in row[1:6]:
            assert str(original) not in anonymized
    assert "riêng tư" not in anonymized

    conn = _connect()
    with conn.cursor() as cur:
        cur.execute("DROP DATABASE IF EXISTS anon_dst")
        cur.execute("CREATE DATABASE anon_dst CHARACTER SET utf8mb4")
    _docker(container, password, ["mariadb", "-uroot", "anon_dst"], stdin=anonymized)

    with conn.cursor() as cur:
        cur.execute("USE anon_dst")
        cur.execute("SELECT COUNT(*) FROM customers")
        assert cur.fetchone()[0] == len(customers)
        cur.execute("SELECT COUNT(*) FROM orders")
        assert cur.fetchone()[0] == len(orders)
        cur.execute(
            "SELECT COUNT(*) FROM orders o LEFT JOIN customers c "
            "ON c.email = o.customer_email WHERE c.id IS NULL"
        )
        assert cur.fetchone()[0] == 0, "foreign key broken"
        cur.execute(
            "SELECT COUNT(*) FROM anon_dst.orders d JOIN anon_src.orders s USING (id) "
            "JOIN anon_src.customers sc ON sc.email = s.customer_email "
            "JOIN anon_dst.customers dc ON dc.email = d.customer_email "
            "WHERE sc.id <> dc.id"
        )
        assert cur.fetchone()[0] == 0, "orders now point to a different customer"
        cur.execute("SELECT COUNT(*) FROM customers WHERE note IS NOT NULL")
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT COUNT(*) FROM customers WHERE cccd NOT REGEXP '^[0-9]{12}$'")
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT SUM(total) FROM orders")
        assert float(cur.fetchone()[0]) == pytest.approx(sum(o[3] for o in orders))
    conn.close()
