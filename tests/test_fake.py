import re

import pytest

from mdanon.fake import FAMILY, GIVEN, MIDDLE, Faker

SECRET = b"unit-test-secret-0123456789"


@pytest.fixture()
def faker() -> Faker:
    return Faker(SECRET)


def test_secret_length() -> None:
    with pytest.raises(ValueError):
        Faker(b"short")


def test_deterministic_and_secret_dependent(faker: Faker) -> None:
    other = Faker(b"another-secret-0123456789")
    assert faker.name("Trần Thị Bích") == faker.name("Trần Thị Bích")
    assert faker.email("a@b.vn") == Faker(SECRET).email("a@b.vn")
    outputs = {faker.email(f"user{i}@x.vn") for i in range(500)}
    assert len(outputs) == 500  # practically collision-free
    assert faker.cccd("001099000001") != other.cccd("001099000001")


def test_name_shape(faker: Faker) -> None:
    family, middle, given = faker.name("Lê Văn Tám").split(" ")
    assert family in FAMILY and middle in MIDDLE and given in GIVEN


def test_email_shape(faker: Faker) -> None:
    assert re.fullmatch(r"[a-z]+\.[a-z]+\.[0-9a-f]{6}@example\.com", faker.email("x@y.vn"))


@pytest.mark.parametrize(
    ("original", "pattern"),
    [
        ("0912345678", r"0\d{9}"),
        ("+84 912 345 678", r"\+84 \d{3} \d{3} \d{3}"),
        ("84912345678", r"84\d{9}"),
        ("091.234.5678", r"0\d{2}\.\d{3}\.\d{4}"),
    ],
)
def test_phone_keeps_format(faker: Faker, original: str, pattern: str) -> None:
    fake = faker.phone(original)
    assert re.fullmatch(pattern, fake), fake
    assert fake != original


def test_cccd_shape(faker: Faker) -> None:
    value = faker.cccd("079203001234")
    assert re.fullmatch(r"\d{12}", value)
    assert 1 <= int(value[:3]) <= 96
    assert value[3] in "0123"


def test_address_two_levels(faker: Faker) -> None:
    address = faker.address("12 Lý Thường Kiệt, Hoàn Kiếm, Hà Nội")
    assert address.startswith("Số ")
    assert address.count(",") == 2
    assert ("Phường" in address) or ("Xã" in address)


def test_hash(faker: Faker) -> None:
    assert re.fullmatch(r"[0-9a-f]{16}", faker.hash("x"))
