"""Dinheiro com Decimal e moeda explícita. Nunca usar float para valores monetários."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

ISO_4217 = frozenset(
    "USD EUR GBP CAD AUD NZD CHF BRL CNY JPY SEK NOK DKK PLN CZK HUF MXN HKD SGD".split()
)
CENT = Decimal("0.01")


class MoneyError(ValueError):
    pass


def D(value: object) -> Decimal:
    """Converte para Decimal rejeitando float (perda de precisão) e valores não finitos."""
    if isinstance(value, Decimal):
        d = value
    elif isinstance(value, bool):
        raise MoneyError("booleano não é valor numérico")
    elif isinstance(value, int):
        d = Decimal(value)
    elif isinstance(value, float):
        raise MoneyError("float não é aceito para dinheiro; use str ou Decimal")
    elif isinstance(value, str):
        s = value.strip().replace(" ", "")
        if not s:
            raise MoneyError("valor vazio")
        try:
            d = Decimal(s)
        except InvalidOperation as exc:
            raise MoneyError(f"valor numérico inválido: {value!r}") from exc
    else:
        raise MoneyError(f"tipo não suportado: {type(value).__name__}")
    if not d.is_finite():
        raise MoneyError("valor não finito")
    return d


def parse_decimal_locale(value: str) -> Decimal:
    """Aceita '1.234,56' (pt-BR/EU) e '1,234.56' (en). Sem ambiguidade silenciosa."""
    s = value.strip().replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    return D(s)


def check_currency(code: str) -> str:
    c = (code or "").strip().upper()
    if c not in ISO_4217:
        raise MoneyError(f"moeda não suportada/ISO 4217 inválida: {code!r}")
    return c


@dataclass(frozen=True, slots=True)
class Money:
    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount", D(self.amount))
        object.__setattr__(self, "currency", check_currency(self.currency))

    def _same(self, other: Money) -> None:
        if self.currency != other.currency:
            raise MoneyError(f"moedas diferentes: {self.currency} vs {other.currency}")

    def __add__(self, other: Money) -> Money:
        self._same(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: Money) -> Money:
        self._same(other)
        return Money(self.amount - other.amount, self.currency)

    def times(self, factor: Decimal | int | str) -> Money:
        return Money(self.amount * D(factor), self.currency)

    def rounded(self) -> Money:
        return Money(self.amount.quantize(CENT, rounding=ROUND_HALF_EVEN), self.currency)

    def as_dict(self) -> dict[str, str]:
        return {"amount": str(self.rounded().amount), "currency": self.currency}


def q2(d: Decimal) -> Decimal:
    return d.quantize(CENT, rounding=ROUND_HALF_EVEN)
