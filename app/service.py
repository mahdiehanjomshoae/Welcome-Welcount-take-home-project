"""
Business logic lives here, and only here. Routers in main.py only parse a
request, call a function from this module, and return its result — they
never touch the balance rules directly. This module, in turn, never writes
a database query itself: it asks a TransactionRepository for data and lets
it handle persistence (see repository.py).

Core design: the transactions table is an append-only ledger (see
models.py). Nothing is ever updated or deleted, so the balance and the
available balance are always *derived* from it, not stored as a counter
that drifts out of sync with reality.
"""

from decimal import Decimal
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Transaction, TransactionType
from .repository import TransactionRepository

ZERO = Decimal("0")


class InsufficientBalanceError(Exception):
    """Raised when a payment out would take the available balance below zero (FR2)."""


def find_existing(
    db: Session, account_id: int, reference: str, type_: TransactionType
) -> Optional[Transaction]:
    return TransactionRepository(db).find_by_reference_and_type(account_id, reference, type_)


def _settled_balance(db: Session, account_id: int) -> Decimal:
    rows = TransactionRepository(db).list_settled(account_id)
    return sum((row.amount for row in rows), ZERO)


def _unsettled_pending_holds(db: Session, account_id: int) -> Decimal:
    """
    Sum of card_pending holds whose reference has not been settled yet.
    Once a card_settled row with the same reference exists, the hold is
    "resolved": its money is now counted through the settled balance
    instead, so it must stop being subtracted here (or it would be
    double-counted).
    """
    repo = TransactionRepository(db)
    settled_refs = repo.list_settled_card_references(account_id)
    pendings = repo.list_pending(account_id)
    return sum(
        (row.amount for row in pendings if row.reference not in settled_refs),
        ZERO,
    )


def get_balance(db: Session, account_id: int) -> Decimal:
    return _settled_balance(db, account_id)


def get_available_balance(db: Session, account_id: int) -> Decimal:
    return _settled_balance(db, account_id) + _unsettled_pending_holds(db, account_id)


def is_pending_unsettled(db: Session, transaction: Transaction) -> bool:
    """True if this is a card_pending row with no matching card_settled yet."""
    if transaction.type != TransactionType.CARD_PENDING:
        return False
    settled_refs = TransactionRepository(db).list_settled_card_references(transaction.account_id)
    return transaction.reference not in settled_refs


def add_transaction(
    db: Session,
    account_id: int,
    amount: Decimal,
    label: str,
    reference: str,
    type_: TransactionType,
) -> Transaction:
    repo = TransactionRepository(db)

    # FR4: the same message (same reference + type) is counted once. Checked
    # first so a replay is a no-op rather than a second balance check.
    existing = repo.find_by_reference_and_type(account_id, reference, type_)
    if existing is not None:
        return existing

    # FR2 + DECISIONS.md Q1: a card_settled transaction always posts, since
    # its funds were already reserved when the matching card_pending hold
    # was authorized. Only a fresh payment out (a transfer, or a brand new
    # card hold) is checked against the available balance.
    if type_ != TransactionType.CARD_SETTLED and amount < ZERO:
        available = get_available_balance(db, account_id)
        if available + amount < ZERO:
            raise InsufficientBalanceError(
                f"This payment of {amount} would take the available balance "
                f"({available}) below zero."
            )

    transaction = Transaction(
        account_id=account_id,
        amount=amount,
        label=label,
        reference=reference,
        type=type_,
    )
    try:
        return repo.add(transaction)
    except IntegrityError:
        # A concurrent request inserted the same (reference, type) first;
        # the unique constraint in models.py is what actually makes FR4
        # race-safe, this is just surfacing that as an idempotent return.
        existing = repo.find_by_reference_and_type(account_id, reference, type_)
        if existing is not None:
            return existing
        raise


def get_account_state(db: Session, account_id: int) -> dict:
    transactions = TransactionRepository(db).list_all(account_id)
    return {
        "balance": get_balance(db, account_id),
        "available_balance": get_available_balance(db, account_id),
        "transactions": transactions,
    }
