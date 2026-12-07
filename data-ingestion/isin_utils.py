"""Shared ISO 6166 ISIN validation helpers."""
import re

ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


def is_valid_isin(value: str) -> bool:
    """Return True only when format and the ISO 6166 Luhn check digit are valid."""
    normalized = str(value or "").strip().upper()
    if not ISIN_RE.fullmatch(normalized):
        return False
    expanded = "".join(
        str(ord(character) - 55) if character.isalpha() else character
        for character in normalized
    )
    total = 0
    parity = len(expanded) % 2
    for index, character in enumerate(expanded):
        digit = int(character)
        if index % 2 == parity:
            digit *= 2
        total += digit // 10 + digit % 10
    return total % 10 == 0
