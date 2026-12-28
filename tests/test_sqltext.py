import pytest

from mdanon.sqltext import (
    DumpSyntaxError,
    Value,
    parse_insert,
    quote,
    statement_complete,
    unescape,
)


@pytest.mark.parametrize(
    "text",
    [
        "plain",
        "it's",
        "back\\slash",
        "new\nline",
        "tab\tand\rcr",
        "nul\0byte",
        "ctrl\x1az",
        "Nguyễn Văn Á",
        "'),('",
        "semi;colon",
        "",
    ],
)
def test_quote_unescape_round_trip(text: str) -> None:
    assert unescape(quote(text)[1:-1]) == text


def test_unescape_variants() -> None:
    assert unescape(r"a\'b") == "a'b"
    assert unescape("a''b") == "a'b"
    assert unescape(r"\"q\"") == '"q"'
    assert unescape(r"50\%") == "50\\%"


def test_parse_extended_insert() -> None:
    sql = (
        "INSERT INTO `kh` VALUES (1,'Nguyễn Văn An','a\\'b',NULL,-3.5e2),"
        "(2,'x),(y;z',_binary 'b\\0',0x0aFF,b'101');"
    )
    ins = parse_insert(sql)
    assert ins is not None
    assert ins.table == "kh" and ins.columns is None
    assert [v.raw for v in ins.rows[0]] == ["1", "'Nguyễn Văn An'", "'a\\'b'", "NULL", "-3.5e2"]
    assert ins.rows[0][2].text() == "a'b"
    assert ins.rows[0][3].is_null
    assert ins.rows[1][1].text() == "x),(y;z"
    assert ins.rows[1][2].raw == "_binary 'b\\0'"
    assert ins.render() == sql


def test_parse_complete_insert_and_variants() -> None:
    ins = parse_insert("INSERT IGNORE INTO `we``ird` (`id`, `ten`) VALUES (1,'a');")
    assert ins is not None
    assert ins.table == "we`ird" and ins.columns == ("id", "ten")
    rep = parse_insert("REPLACE INTO `t` VALUES (1);")
    assert rep is not None and rep.head.startswith("REPLACE")
    assert parse_insert("CREATE TABLE `t` (id int);") is None


@pytest.mark.parametrize(
    "bad",
    [
        "INSERT INTO `t` VALUES (1,'open);",
        "INSERT INTO `t` VALUES (1, NOW());",
        "INSERT INTO `t` VALUES (1) ON DUPLICATE KEY UPDATE a=1;",
        "INSERT INTO `t` VALUES 1;",
    ],
)
def test_parse_rejects_unsupported(bad: str) -> None:
    with pytest.raises(DumpSyntaxError) as exc:
        parse_insert(bad)
    assert "open" not in str(exc.value)  # messages never echo values


def test_statement_complete() -> None:
    assert statement_complete("INSERT INTO `t` VALUES ('a;');\n")
    assert not statement_complete("INSERT INTO `t` VALUES ('a;\n")
    assert not statement_complete("INSERT INTO `t` VALUES ('it''s;")
    assert statement_complete("INSERT INTO `t` VALUES ('it''s');")


def test_value_helpers() -> None:
    assert Value("NULL").is_null and not Value("'NULL'").is_null
    assert Value("12").text() == "12"
