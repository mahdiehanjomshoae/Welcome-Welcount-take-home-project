import enum
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime
from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import relationship

from .db import Base


class TransactionType(str, enum.Enum):
    TRANSFER = "transfer"
    CARD_PENDING = "card_pending"
    CARD_SETTLED = "card_settled"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Account(Base):
    """A single newcomer account. Multi-account support is out of scope (see PRD non-goals)."""

    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=_utcnow)

    transactions = relationship("Transaction", back_populates="account")


class Transaction(Base):
    """
    One immutable ledger entry. Nothing is ever updated or deleted here: the
    balance and available balance are always derived from this table, never
    stored as a mutable counter (see DECISIONS.md / README for why).
    """

    __tablename__ = "transactions"
    __table_args__ = (
        # FR4: the same message (same reference + type) is counted once.
        # Enforced at the database level so a concurrent duplicate can't
        # slip in between a check and a write.
        UniqueConstraint("reference", "type", name="uq_transactions_reference_type"),
    )

    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    label = Column(String, nullable=False)
    reference = Column(String, nullable=False, index=True)
    type = Column(SAEnum(TransactionType), nullable=False)
    created_at = Column(DateTime, default=_utcnow, index=True)

    account = relationship("Account", back_populates="transactions")
