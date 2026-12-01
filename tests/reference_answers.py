"""Known-good answers, used to prove that each code grader's expected values are right."""

IBAN = '''```python
def is_valid_iban(iban: str) -> bool:
    s = iban.replace(" ", "").upper()
    if not 15 <= len(s) <= 34 or not s.isalnum():
        return False
    moved = s[4:] + s[:4]
    digits = "".join(str(int(ch, 36)) for ch in moved)
    return int(digits) % 97 == 1
```'''

LUHN = '''```python
def luhn_valid(number: str) -> bool:
    if not number or not number.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0
```'''

RF = '''```python
def is_valid_rf(ref: str) -> bool:
    s = ref.replace(" ", "").upper()
    if not (5 <= len(s) <= 25 and s.startswith("RF") and s[2:4].isdigit() and s[4:].isalnum()):
        return False
    moved = s[4:] + s[:4]
    return int("".join(str(int(ch, 36)) for ch in moved)) % 97 == 1
```'''

BIC = '''```python
import re

def is_valid_bic(bic: str) -> bool:
    return re.fullmatch(r"[A-Z0-9]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?", bic) is not None
```'''

MINOR_UNITS = '''```python
from decimal import Decimal

UNITS = {"EUR": 2, "USD": 2, "JPY": 0, "ISK": 0, "BHD": 3, "KWD": 3, "TND": 3, "CLF": 4, "TRY": 2}

def to_minor_units(amount: str, currency: str) -> int:
    if currency not in UNITS:
        raise ValueError(currency)
    value = Decimal(amount)
    if -value.as_tuple().exponent > UNITS[currency]:
        raise ValueError("too many decimal places")
    return int(value.scaleb(UNITS[currency]))
```'''

INTEREST = '''```python
from decimal import Decimal, ROUND_HALF_UP

def accrued_interest(balance: str, rate_pct: str, days: int) -> str:
    value = Decimal(balance) * Decimal(rate_pct) / Decimal(36500) * Decimal(days)
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
```'''

# A port that looks right but rounds half to even (Python's default): fails the 182.5 / 1% / 1 day case.
INTEREST_HALF_EVEN = '''```python
from decimal import Decimal

def accrued_interest(balance: str, rate_pct: str, days: int) -> str:
    value = Decimal(balance) * Decimal(rate_pct) / Decimal(36500) * Decimal(days)
    return str(round(value, 2))
```'''

STANDARDS = {
    "iban-check": IBAN, "luhn-check": LUHN, "rf-creditor-reference": RF,
    "bic-format": BIC, "iso4217-minor-units": MINOR_UNITS, "cobol-decimal-interest": INTEREST,
}
