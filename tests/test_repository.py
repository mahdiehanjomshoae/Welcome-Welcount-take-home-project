"""
Unit tests for TransactionRepository on its own — no FastAPI, no
service.py, just the persistence layer against a real (in-memory) SQLite
database. These exist to prove the repository behaves correctly in
isolation, independent of the business rules that sit on top of it in
service.py.
"""

from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import Account, Transaction, TransactionType
from app.repository import TransactionRepository

ACCOUNT_ID = 1


@pytest.fixture()
def repo():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Session = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    db = Session()
    db.add(Account(id=ACCOUNT_ID))
    db.commit()

    try:
        yield TransactionRepository(db)
    finally:
        db.close()


def _transaction(**overrides) -> Transaction:
    defaults = dict(
        account_id=ACCOUNT_ID,
        amount=Decimal("10"),
        label="test",
        reference="ref-1",
        type=TransactionType.TRANSFER,
    )
    defaults.update(overrides)
    return Transaction(**defaults)


def test_add_persists_and_assigns_an_id(repo):
    saved = repo.add(_transaction())
    assert saved.id is not None
    assert repo.find_by_reference_and_type(ACCOUNT_ID, "ref-1", TransactionType.TRANSFER).id == saved.id


def test_find_by_reference_and_type_returns_none_when_absent(repo):
    assert repo.find_by_reference_and_type(ACCOUNT_ID, "does-not-exist", TransactionType.TRANSFER) is None


def test_add_raises_integrity_error_on_duplicate_reference_and_type(repo):
    """
    The repository itself does not deduplicate — that decision belongs to
    service.py. What the repository guarantees is that the database refuses
    a second (reference, type) pair, which is what makes FR4 race-safe.
    """
    repo.add(_transaction(reference="dup", type=TransactionType.TRANSFER))
    with pytest.raises(IntegrityError):
        repo.add(_transaction(reference="dup", type=TransactionType.TRANSFER, amount=Decimal("99")))


def test_add_allows_same_reference_with_a_different_type(repo):
    """A card_pending and its later card_settled share a reference but not a type."""
    repo.add(_transaction(reference="card-1", type=TransactionType.CARD_PENDING, amount=Decimal("-30")))
    settled = repo.add(_transaction(reference="card-1", type=TransactionType.CARD_SETTLED, amount=Decimal("-28")))
    assert settled.id is not None


def test_list_settled_includes_transfer_and_card_settled_only(repo):
    repo.add(_transaction(reference="r1", type=TransactionType.TRANSFER, amount=Decimal("100")))
    repo.add(_transaction(reference="r2", type=TransactionType.CARD_PENDING, amount=Decimal("-10")))
    repo.add(_transaction(reference="r3", type=TransactionType.CARD_SETTLED, amount=Decimal("-5")))

    settled_types = {row.type for row in repo.list_settled(ACCOUNT_ID)}
    assert settled_types == {TransactionType.TRANSFER, TransactionType.CARD_SETTLED}


def test_list_pending_only_returns_card_pending_rows(repo):
    repo.add(_transaction(reference="r1", type=TransactionType.TRANSFER, amount=Decimal("100")))
    repo.add(_transaction(reference="r2", type=TransactionType.CARD_PENDING, amount=Decimal("-10")))

    pending = repo.list_pending(ACCOUNT_ID)
    assert len(pending) == 1
    assert pending[0].reference == "r2"


def test_list_settled_card_references_only_contains_card_settled_refs(repo):
    repo.add(_transaction(reference="r1", type=TransactionType.CARD_PENDING, amount=Decimal("-10")))
    repo.add(_transaction(reference="r2", type=TransactionType.CARD_SETTLED, amount=Decimal("-9")))

    assert repo.list_settled_card_references(ACCOUNT_ID) == {"r2"}


def test_list_all_orders_newest_first(repo):
    first = repo.add(_transaction(reference="r1", type=TransactionType.TRANSFER, amount=Decimal("1")))
    second = repo.add(_transaction(reference="r2", type=TransactionType.TRANSFER, amount=Decimal("2")))

    rows = repo.list_all(ACCOUNT_ID)
    assert [row.id for row in rows] == [second.id, first.id]
