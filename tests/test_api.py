from fastapi.testclient import TestClient
import pytest

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    test_db_path = tmp_path / "test_expense_tracker.db"
    # Changed from "DB_PATH" to "DEFAULT_DB_PATH" to match app/db.py's constant name
    monkeypatch.setattr(db, "DEFAULT_DB_PATH", test_db_path, raising=False)

    # Changed from () to (_db_path=None) so calls passing db_path (such as init_db()) don't raise TypeError
    def _test_connection(_db_path=None):
        conn = db.sqlite3.connect(test_db_path)
        conn.row_factory = db.sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    monkeypatch.setattr(db, "get_connection", _test_connection)
    monkeypatch.setattr("app.main.get_connection", _test_connection)

    with TestClient(app) as test_client:
        yield test_client


def test_health_check(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_create_and_list_categories_and_reject_duplicate(client: TestClient):
    create_res = client.post(
        "/categories",
        json={"name": "Food", "monthly_budget_cents": 50000},
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["id"] == 1
    assert created["name"] == "Food"
    assert created["monthly_budget_cents"] == 50000

    # Duplicate category name should trigger UNIQUE constraint -> 409 Conflict
    dup_res = client.post(
        "/categories",
        json={"name": "Food", "monthly_budget_cents": 30000},
    )
    assert dup_res.status_code == 409

    list_res = client.get("/categories")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1


def test_transactions_foreign_key_and_budget_summary(client: TestClient):
    # Create two categories: Food (has transactions) and Rent (zero transactions)
    food = client.post(
        "/categories",
        json={"name": "Food", "monthly_budget_cents": 50000},
    ).json()
    rent = client.post(
        "/categories",
        json={"name": "Rent", "monthly_budget_cents": 150000},
    ).json()

    # Invalid category_id should fail foreign key check -> 400 Bad Request
    bad_tx = client.post(
        "/transactions",
        json={
            "category_id": 999,
            "amount_cents": 1200,
            "note": "Should fail",
            "occurred_on": "2026-12-10",
        },
    )
    assert bad_tx.status_code == 400

    # Insert transactions across December 2026 and January 2027
    tx1 = client.post(
        "/transactions",
        json={
            "category_id": food["id"],
            "amount_cents": 1250,
            "note": "Lunch",
            "occurred_on": "2026-12-13",
        },
    )
    assert tx1.status_code == 201

    tx2 = client.post(
        "/transactions",
        json={
            "category_id": food["id"],
            "amount_cents": 2750,
            "note": "Groceries",
            "occurred_on": "2026-12-14",
        },
    )
    assert tx2.status_code == 201

    tx_other_month = client.post(
        "/transactions",
        json={
            "category_id": food["id"],
            "amount_cents": 9000,
            "note": "January meal",
            "occurred_on": "2027-01-05",
        },
    )
    assert tx_other_month.status_code == 201

    # Filter transactions by category_id
    filtered_tx = client.get(f"/transactions?category_id={food['id']}")
    assert filtered_tx.status_code == 200
    assert len(filtered_tx.json()) == 3

    # Check budget summary for 2026-12: Food spent = 4000, Rent spent = 0
    summary_res = client.get("/budgets/summary?month=2026-12")
    assert summary_res.status_code == 200
    summary_by_name = {item["category_name"]: item for item in summary_res.json()}

    assert summary_by_name["Food"]["spent_cents"] == 4000
    assert summary_by_name["Food"]["remaining_cents"] == 46000

    assert summary_by_name["Rent"]["spent_cents"] == 0
    assert summary_by_name["Rent"]["remaining_cents"] == 150000