"""Functional unit tests for Round 1 (LedgerRepository)."""

from service import LedgerRepository


def test_search_entries_by_owner() -> None:
    repo = LedgerRepository()
    rows = repo.search_entries("alice")
    assert len(rows) == 2
    assert {r["category"] for r in rows} == {"cloud", "gpu"}
    assert all(r["owner"] == "alice" for r in rows)


def test_search_entries_with_category_filter() -> None:
    repo = LedgerRepository()
    rows = repo.search_entries("alice", category="gpu")
    assert len(rows) == 1
    assert rows[0]["amount_cents"] == 8900
    assert rows[0]["memo"] == "Nosana inference node"


def test_get_total_cents_known_and_unknown_owner() -> None:
    repo = LedgerRepository()
    assert repo.get_total_cents("alice") == 13400
    assert repo.get_total_cents("bob") == 1000
    assert repo.get_total_cents("nobody") == 0
