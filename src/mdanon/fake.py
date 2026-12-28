"""Deterministic Vietnamese fake values derived from HMAC-SHA256.

The same (secret, kind, original) always gives the same fake value, so a
customer's e-mail anonymized in ``customers`` matches the one in ``orders``
and foreign keys keep working. Without the secret the mapping cannot be
recomputed or reversed by brute force over likely inputs.

All word lists were written for this project.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata

FAMILY = (
    "Nguyễn",
    "Trần",
    "Lê",
    "Phạm",
    "Hoàng",
    "Huỳnh",
    "Phan",
    "Vũ",
    "Võ",
    "Đặng",
    "Bùi",
    "Đỗ",
    "Hồ",
    "Ngô",
    "Dương",
    "Lý",
    "Đinh",
    "Mai",
    "Trịnh",
    "Lương",
)
MIDDLE = (
    "Văn",
    "Thị",
    "Hữu",
    "Đức",
    "Minh",
    "Thanh",
    "Ngọc",
    "Quang",
    "Thu",
    "Hoài",
    "Gia",
    "Bảo",
    "Xuân",
    "Kim",
    "Phương",
    "Anh",
    "Công",
    "Thái",
)
GIVEN = (
    "An",
    "Bình",
    "Châu",
    "Dũng",
    "Giang",
    "Hà",
    "Hải",
    "Hạnh",
    "Hiếu",
    "Hoa",
    "Hùng",
    "Huy",
    "Khánh",
    "Lan",
    "Linh",
    "Long",
    "Mai",
    "Minh",
    "Nam",
    "Nga",
    "Ngân",
    "Nhung",
    "Phong",
    "Phúc",
    "Quân",
    "Quỳnh",
    "Sơn",
    "Tâm",
    "Thảo",
    "Thắng",
    "Trang",
    "Trung",
    "Tuấn",
    "Vy",
    "Yến",
    "Khoa",
    "Đạt",
    "Hương",
    "Lộc",
    "Thư",
)
STREET_WORDS = (
    "Hoa Sen",
    "Cây Gạo",
    "Bến Đá",
    "Sông Mây",
    "Đồi Thông",
    "Gò Xoài",
    "Bãi Cát",
    "Rừng Tre",
    "Suối Bạc",
    "Hồ Sen",
    "Cầu Gỗ",
    "Vườn Cau",
    "Đầm Sen",
    "Trúc Xanh",
)
WARD_WORDS = (
    "An Bình",
    "Tân Lộc",
    "Phú Hòa",
    "Hòa Thuận",
    "Thịnh Phát",
    "Bình Minh",
    "Đông Hưng",
    "Tây Sơn",
    "Nam Thành",
    "Bắc Hà",
    "Long Phú",
    "Phước Hải",
)
PROVINCES = (
    "Hà Nội",
    "TP. Hồ Chí Minh",
    "Hải Phòng",
    "Đà Nẵng",
    "Cần Thơ",
    "Huế",
    "Quảng Ninh",
    "Lạng Sơn",
    "Cao Bằng",
    "Nghệ An",
    "Thanh Hóa",
    "Hà Tĩnh",
    "Điện Biên",
    "Lai Châu",
    "Sơn La",
)
# Mobile prefixes after the leading 0 (two digits).
MOBILE_PREFIXES = (
    "32",
    "33",
    "34",
    "35",
    "36",
    "37",
    "38",
    "39",
    "56",
    "58",
    "59",
    "70",
    "76",
    "77",
    "78",
    "79",
    "81",
    "82",
    "83",
    "84",
    "85",
    "86",
    "88",
    "89",
    "90",
    "91",
    "93",
    "94",
    "96",
    "97",
    "98",
)
# First three digits of a 12-digit CCCD number (place-of-registration code).
CCCD_PLACE_CODES = tuple(f"{n:03d}" for n in range(1, 97))

_DIGIT_RE = re.compile(r"\d")


class Faker:
    """Generates fake values; one instance per secret."""

    def __init__(self, secret: bytes) -> None:
        if len(secret) < 16:
            raise ValueError("secret must be at least 16 bytes")
        self._secret = secret

    def digest(self, kind: str, original: str) -> bytes:
        message = kind.encode() + b"\x00" + original.encode("utf-8")
        return hmac.new(self._secret, message, hashlib.sha256).digest()

    def _stream(self, kind: str, original: str) -> _Picker:
        return _Picker(self.digest(kind, original))

    def hash(self, original: str) -> str:
        return self.digest("hash", original).hex()[:16]

    def name(self, original: str) -> str:
        p = self._stream("name", original)
        return f"{p.choice(FAMILY)} {p.choice(MIDDLE)} {p.choice(GIVEN)}"

    def email(self, original: str) -> str:
        p = self._stream("email", original)
        given, family = _ascii(p.choice(GIVEN)), _ascii(p.choice(FAMILY))
        return f"{given}.{family}.{p.hex(6)}@example.com"

    def phone(self, original: str) -> str:
        """Replace digits in place, keeping +84 / 84 / 0 prefixes and separators."""
        p = self._stream("phone", original)
        digits = _DIGIT_RE.findall(original)
        if original.lstrip().startswith("+84") or (len(digits) == 11 and digits[:2] == ["8", "4"]):
            keep = 2
        elif digits[:1] == ["0"]:
            keep = 1
        else:
            keep = 0
        new = digits[:keep] + list(p.choice(MOBILE_PREFIXES))
        new += [str(p.below(10)) for _ in range(len(digits) - len(new))]
        new = new[: len(digits)]
        it = iter(new)
        return _DIGIT_RE.sub(lambda _: next(it), original)

    def cccd(self, original: str) -> str:
        """12 digits: place code, century/sex digit (0-3), birth year, 6 digits."""
        p = self._stream("cccd", original)
        return (
            p.choice(CCCD_PLACE_CODES)
            + str(p.below(4))
            + f"{p.below(100):02d}"
            + "".join(str(p.below(10)) for _ in range(6))
        )

    def address(self, original: str) -> str:
        """Two-level administrative address: ward/commune + province/city."""
        p = self._stream("address", original)
        ward_type = p.choice(("Phường", "Xã"))
        return (
            f"Số {p.below(300) + 1} đường {p.choice(STREET_WORDS)}, "
            f"{ward_type} {p.choice(WARD_WORDS)}, {p.choice(PROVINCES)}"
        )


class _Picker:
    """Draws small integers from a digest (re-hashing when exhausted)."""

    def __init__(self, seed: bytes) -> None:
        self._pool = seed
        self._pos = 0

    def _byte(self) -> int:
        if self._pos >= len(self._pool):
            self._pool = hashlib.sha256(self._pool).digest()
            self._pos = 0
        value = self._pool[self._pos]
        self._pos += 1
        return value

    def below(self, n: int) -> int:
        value = (self._byte() << 16) | (self._byte() << 8) | self._byte()
        return value % n

    def choice(self, items: tuple[str, ...]) -> str:
        return items[self.below(len(items))]

    def hex(self, length: int) -> str:
        return "".join(f"{self._byte():02x}" for _ in range((length + 1) // 2))[:length]


def _ascii(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.replace("Đ", "D").replace("đ", "d"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()
