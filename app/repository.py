"""
The only place in this codebase that writes a SQLAlchemy query.

service.py holds the business rules (what counts as a duplicate, what
"available balance" means); this module only knows how to fetch and store
Transaction rows. That split means service.py never has to change if we
ever change how transactions are stored, and it could be tested against a
fake repository instead of a real database, without touching a single
business rule.
"""

from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Transaction, TransactionType

SETTLED_TYPES = (TransactionType.TRANSFER, TransactionType.CARD_SETTLED)


class TransactionRepository:
    def __init__(self, db: Session):
        self._db = db

    def find_by_reference_and_type(
        self, account_id: int, reference: str, type_: TransactionType
    ) -> Optional[Transaction]:
        return (
            self._db.query(Transaction)
            .filter(
                Transaction.account_id == account_id,
                Transaction.reference == reference,
                Transaction.type == type_,
            )
            .first()
        )

    def list_settled(self, account_id: int) -> list[Transaction]:
        """transfer + card_settled rows: money that has actually moved."""
        return (
            self._db.query(Transaction)
            .filter(
                Transaction.account_id == account_id,
                Transaction.type.in_(SETTLED_TYPES),
            )
            .all()
        )

    def list_settled_card_references(self, account_id: int) -> set[str]:
        rows = (
            self._db.query(Transaction.reference)
            .filter(
                Transaction.account_id == account_id,
                Transaction.type == TransactionType.CARD_SETTLED,
            )
            .all()
        )
        return {reference for (reference,) in rows}

    def list_pending(self, account_id: int) -> list[Transaction]:
        return (
            self._db.query(Transaction)
            .filter(
                Transaction.account_id == account_id,
                Transaction.type == TransactionType.CARD_PENDING,
            )
            .all()
        )

    def list_all(self, account_id: int) -> list[Transaction]:
        """Every transaction for the account, newest first."""
        return (
            self._db.query(Transaction)
            .filter(Transaction.account_id == account_id)
            .order_by(Transaction.created_at.desc(), Transaction.id.desc())
            .all()
        )

    def add(self, transaction: Transaction) -> Transaction:
        """
        Insert a new transaction. Raises IntegrityError on a (reference,
        type) collision; the caller (service.add_transaction) decides what
        that means — here, it means a concurrent request just inserted the
        same duplicate first.
        """
        self._db.add(transaction)
        try:
            self._db.commit()
        except IntegrityError:
            self._db.rollback()
            raise
        self._db.refresh(transaction)
        return transaction
