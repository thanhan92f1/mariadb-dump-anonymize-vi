> **English** | [Tiếng Việt](README.vi.md)

# mariadb-dump-anonymize-vi

`mdanon` streams a `mariadb-dump` SQL file and replaces personal data with
realistic **Vietnamese** fake values, so you can hand a production-shaped
database to developers, testers or an AI agent without handing over people's
data.

* Real SQL lexer for `mariadb-dump` output: quoted strings with `\'`, `''`,
  `\n`, `\0`, multi-row (extended) `INSERT`, `--complete-insert`,
  `INSERT IGNORE`, `REPLACE`, `_binary '…'`, `0x…`, `NULL`. Statements it does
  not understand are an error, never passed through half-anonymized.
* Rules per `table.column` in YAML.
* **Deterministic HMAC-SHA256 mapping**: the same original value always gets
  the same fake value (per secret), so foreign keys and joins keep working
  across tables. Without the secret the mapping cannot be recomputed.
* Fake data generated from word lists written for this project: full names
  (họ + tên đệm + tên), phone numbers (format-preserving: `0…`, `+84 …`,
  `84…`, separators kept), e-mails at `example.com`, 12-digit CCCD-shaped
  numbers, two-level addresses (phường/xã + tỉnh/thành phố).
* **Never logs original values**: logs and error messages contain only table
  and column names and counts.
* Streaming, constant memory per statement; no database connection needed.

> An independent personal project. Not an official product of, and not
> endorsed by, the MariaDB Foundation or MariaDB plc. MariaDB is a trademark
> of MariaDB plc / MariaDB Foundation.

## Quick start

```bash
pip install git+https://github.com/thanhan92f1/mariadb-dump-anonymize-vi@v0.1.0

mariadb-dump --single-transaction shop > shop.sql
export MDANON_SECRET="$(openssl rand -hex 32)"   # keep it secret, or discard it
mdanon --rules rules.yaml shop.sql -o shop-anon.sql
mariadb shop_dev < shop-anon.sql
```

The secret is read from an environment variable (`--secret-env` to change the
name), never from the command line. Use the same secret for dumps that must
stay consistent with each other; use a fresh one when that is not needed.

## Rules

```yaml
version: 1
tables:
  customers:
    full_name: name
    email: email
    phone: phone
    cccd: cccd
    address: address
    note: "null"
    password_hash: hash
  orders:
    customer_email: email   # same strategy -> same fake -> FK still valid
```

| strategy | output |
|---|---|
| `keep` | unchanged (explicit documentation that a column was reviewed) |
| `null` | `NULL` |
| `hash` | 16 hex chars of HMAC-SHA256 |
| `name` | `Họ Tên-đệm Tên`, e.g. `Phạm Ngọc Linh` |
| `phone` | Vietnamese mobile number in the original's format |
| `email` | `given.family.xxxxxx@example.com` |
| `cccd` | 12 digits: place code, century/sex digit, year, 6 digits |
| `address` | `Số 12 đường Hoa Sen, Phường An Bình, Huế` |

`NULL` input always stays `NULL`. Columns not listed are copied unchanged, and
a rule naming a column that does not exist is an error (catches typos).
Generated values are random-looking but not guaranteed unique; for UNIQUE
columns the space is large (e-mail has 24 random bits plus name parts) but
check your import.

## Tests

* Unit tests: lexer edge cases, escaping round trip, rules validation,
  determinism, format checks, "no values in logs".
* Round trip in CI against MariaDB **10.11, 11.4 and 11.8**: build a schema
  with UNIQUE and FOREIGN KEY constraints and 600 rows, `mariadb-dump` it
  (extended inserts, one row per insert, `--complete-insert`), anonymize,
  import into a new database, then check row counts, that no original value
  remains, that every order still points to the same customer, and that
  constraints hold.

## Limitations

* Only literal values as written by `mariadb-dump` (not arbitrary SQL).
* Free-text columns can contain personal data in any form: use `null` or
  `hash` for them rather than hoping.
* Anonymization lowers risk; it is not a legal guarantee. Review what you
  share.

## License

MIT — see [LICENSE](LICENSE).
