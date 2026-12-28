import io
import logging
from pathlib import Path

import pytest

from mdanon.anonymize import Anonymizer
from mdanon.cli import run
from mdanon.rules import load_rules, parse_rules
from mdanon.sqltext import DumpSyntaxError

SECRET = b"unit-test-secret-0123456789"

DUMP = """\
-- MariaDB dump
/*!40101 SET NAMES utf8mb4 */;
DROP TABLE IF EXISTS `customers`;
CREATE TABLE `customers` (
  `id` int(11) NOT NULL,
  `full_name` varchar(100) NOT NULL,
  `email` varchar(100) NOT NULL,
  `phone` varchar(20) DEFAULT NULL,
  `note` text DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
INSERT INTO `customers` VALUES (1,'Trần Thị Bích','bich@corp.vn','0912345678','VIP'),\
(2,'Lê Văn Tám','tam@corp.vn',NULL,'it''s; fine');
CREATE TABLE `orders` (
  `id` int(11) NOT NULL,
  `customer_email` varchar(100) NOT NULL,
  `total` decimal(10,2) NOT NULL
) ENGINE=InnoDB;
INSERT INTO `orders` VALUES (10,'bich@corp.vn',100.50),(11,'tam@corp.vn',7.00);
INSERT INTO `untouched` VALUES (1,'keep me');
"""

RULES = parse_rules(
    {
        "version": 1,
        "tables": {
            "customers": {
                "full_name": "name",
                "email": "email",
                "phone": "phone",
                "note": "null",
                "id": "keep",
            },
            "orders": {"customer_email": "email"},
        },
    }
)


def _run(dump: str = DUMP) -> tuple[str, Anonymizer]:
    anonymizer = Anonymizer(RULES, SECRET)
    out = io.StringIO()
    anonymizer.process(io.StringIO(dump), out)
    return out.getvalue(), anonymizer


def test_values_replaced_and_structure_kept() -> None:
    out, anonymizer = _run()
    for original in ["Trần Thị Bích", "bich@corp.vn", "0912345678", "VIP", "tam@corp.vn"]:
        assert original not in out
    assert "CREATE TABLE `customers`" in out
    assert "(1,'keep me')" in out  # tables without rules pass through
    assert ",NULL,NULL)" in out  # NULL phone stays NULL; note nulled
    assert "100.50" in out
    assert anonymizer.stats.rows == 4
    assert anonymizer.stats.replaced["customers.email"] == 2


def test_referential_consistency() -> None:
    out, anonymizer = _run()
    fake_email = anonymizer.faker.email("bich@corp.vn")
    assert out.count(fake_email) == 2  # customers + orders


def test_multiline_statement() -> None:
    dump = DUMP.replace("'VIP'", "'line one\nline two'")
    out, _ = _run(dump)
    assert "line one" not in out


def test_never_logs_values(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="mdanon"):
        _run()
    assert "Bích" not in caplog.text and "corp.vn" not in caplog.text
    assert "customers.email=2" in caplog.text


def test_unknown_column_in_rules() -> None:
    rules = parse_rules({"version": 1, "tables": {"customers": {"nope": "hash"}}})
    with pytest.raises(ValueError, match="unknown columns"):
        Anonymizer(rules, SECRET).process(io.StringIO(DUMP), io.StringIO())


def test_insert_without_known_columns() -> None:
    rules = parse_rules({"version": 1, "tables": {"ghost": {"a": "hash"}}})
    with pytest.raises(DumpSyntaxError):
        Anonymizer(rules, SECRET).process(
            io.StringIO("INSERT INTO `ghost` VALUES (1);\n"), io.StringIO()
        )


def test_truncated_dump() -> None:
    with pytest.raises(DumpSyntaxError):
        _run("INSERT INTO `orders` VALUES (1,'open\n")


@pytest.mark.parametrize(
    "data",
    [
        None,
        {"version": 2},
        {"version": 1, "tables": {}},
        {"version": 1, "tables": {"t": {"c": "shred"}}},
    ],
)
def test_bad_rules(data: object) -> None:
    with pytest.raises(ValueError):
        parse_rules(data)


def test_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rules = tmp_path / "rules.yaml"
    rules.write_text("version: 1\ntables:\n  orders:\n    customer_email: email\n")
    assert load_rules(rules).for_table("orders") == {"customer_email": "email"}
    src, dst = tmp_path / "in.sql", tmp_path / "out.sql"
    src.write_text(DUMP, encoding="utf-8")
    monkeypatch.delenv("MDANON_SECRET", raising=False)
    with pytest.raises(ValueError, match="MDANON_SECRET"):
        run(["--rules", str(rules), str(src), "-o", str(dst)])
    monkeypatch.setenv("MDANON_SECRET", "cli-test-secret-0123456789")
    assert run(["-q", "--rules", str(rules), str(src), "-o", str(dst)]) == 0
    assert "bich@corp.vn" in dst.read_text()  # customers not in these rules
    assert "'bich@corp.vn',100.50" not in dst.read_text()
