from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, field_validator

from .models import TransactionType


def reject_sub_cent_precision(amount: Decimal) -> Decimal:
    """
    The amount column is Numeric(12, 2) — two decimal places, i.e. cents.
    Without this check, a value like 10.456 would be silently rounded to
    10.46 by the database, which hides a real client-side bug instead of
    reporting it. Better to refuse it with a clear message (consistent
    with how FR2 refuses an overdraft, instead of silently clamping it).
    """
    if amount.as_tuple().exponent < -2:
        raise ValueError(f"amount must have at most 2 decimal places (cents), got {amount}")
    return amount


class TransactionCreate(BaseModel):
    amount: Decimal
    label: str
    reference: str
    type: TransactionType

    @field_validator("amount")
    @classmethod
    def _amount_precision(cls, value: Decimal) -> Decimal:
        return reject_sub_cent_precision(value)


class TransactionOut(BaseModel):
    id: int
    amount: Decimal
    label: str
    reference: str
    type: TransactionType
    created_at: datetime
    pending: bool  # True only for a card_pending row not yet settled


class AccountState(BaseModel):
    balance: Decimal
    available_balance: Decimal
    transactions: list[TransactionOut]
