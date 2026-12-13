from contextlib import asynccontextmanager
from datetime import date
import sqlite3

from fastapi import FastAPI, HTTPException, Query, status

from app.db import get_connection, init_db
from app.schemas import (
    BudgetSummaryItem,
    CategoryCreate,
    CategoryResponse,
    TransactionCreate,
    TransactionResponse,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Initialize SQLite tables and constraints when the application starts up
    init_db()
    yield
    # Nothing to tear down on shutdown for SQLite connections opened per request


app = FastAPI(title="Personal Expense & Budget Tracker API", lifespan=lifespan)


@app.get("/health")
def health_check() -> dict[str, str]:
    # Lightweight readiness response to confirm the API server is reachable
    return {"status": "ok"}


@app.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryCreate) -> CategoryResponse:
    # Open a connection with foreign keys enabled and insert the validated category
    with get_connection() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO categories (name, monthly_budget_cents)
                VALUES (?, ?)
                """,
                (payload.name.strip(), payload.monthly_budget_cents),
            )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            # Convert duplicate name or constraint failures into a 409 Conflict HTTP response
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Category already exists or violates constraints.",
            ) from exc

        # Fetch the newly inserted row using lastrowid so we return its generated ID
        row = conn.execute(
            "SELECT id, name, monthly_budget_cents FROM categories WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()

    return CategoryResponse(**dict(row))


@app.get("/categories", response_model=list[CategoryResponse])
def list_categories() -> list[CategoryResponse]:
    # Query all categories in ascending ID order and map each row to CategoryResponse
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, name, monthly_budget_cents FROM categories ORDER BY id ASC"
        ).fetchall()
    return [CategoryResponse(**dict(r)) for r in rows]


@app.post("/transactions", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
def create_transaction(payload: TransactionCreate) -> TransactionResponse:
    # Insert a new transaction linked to category_id; SQLite enforces foreign key existence
    with get_connection() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO transactions (category_id, amount_cents, note, occurred_on)
                VALUES (?, ?, ?, ?)
                """,
                (
                    payload.category_id,
                    payload.amount_cents,
                    payload.note,
                    payload.occurred_on.isoformat(),
                ),
            )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            # Map foreign key or check constraint failures (e.g., missing category_id) to 400 Bad Request
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid category_id or transaction constraint violated.",
            ) from exc

        # Retrieve the created transaction record with its database-assigned ID
        row = conn.execute(
            """
            SELECT id, category_id, amount_cents, note, occurred_on
            FROM transactions
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()

    return TransactionResponse(**dict(row))


@app.get("/transactions", response_model=list[TransactionResponse])
def list_transactions(
    category_id: int | None = Query(default=None, gt=0),
) -> list[TransactionResponse]:
    # Filter by category_id when provided; otherwise return all transactions ordered by newest first
    with get_connection() as conn:
        if category_id is not None:
            rows = conn.execute(
                """
                SELECT id, category_id, amount_cents, note, occurred_on
                FROM transactions
                WHERE category_id = ?
                ORDER BY occurred_on DESC, id DESC
                """,
                (category_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, category_id, amount_cents, note, occurred_on
                FROM transactions
                ORDER BY occurred_on DESC, id DESC
                """
            ).fetchall()

    return [TransactionResponse(**dict(r)) for r in rows]


@app.get("/budgets/summary", response_model=list[BudgetSummaryItem])
def get_budget_summary(
    month: str | None = Query(
        default=None,
        pattern=r"^\d{4}-\d{2}$",
        description="Optional filter in YYYY-MM format, e.g. 2026-12",
    ),
) -> list[BudgetSummaryItem]:
    # Use a LEFT JOIN so categories with zero matching transactions still appear with 0 spent
    with get_connection() as conn:
        if month is not None:
            # Filter transactions by YYYY-MM inside ON so zero-spend categories aren't dropped
            rows = conn.execute(
                """
                SELECT
                    c.id AS category_id,
                    c.name AS category_name,
                    c.monthly_budget_cents AS monthly_budget_cents,
                    COALESCE(SUM(t.amount_cents), 0) AS spent_cents
                FROM categories c
                LEFT JOIN transactions t
                    ON t.category_id = c.id
                    AND substr(t.occurred_on, 1, 7) = ?
                GROUP BY c.id, c.name, c.monthly_budget_cents
                ORDER BY c.id ASC
                """,
                (month,),
            ).fetchall()
        else:
            # Sum all transactions across all dates per category
            rows = conn.execute(
                """
                SELECT
                    c.id AS category_id,
                    c.name AS category_name,
                    c.monthly_budget_cents AS monthly_budget_cents,
                    COALESCE(SUM(t.amount_cents), 0) AS spent_cents
                FROM categories c
                LEFT JOIN transactions t
                    ON t.category_id = c.id
                GROUP BY c.id, c.name, c.monthly_budget_cents
                ORDER BY c.id ASC
                """
            ).fetchall()

    # Compute remaining_cents in integer cents for each category summary item
    results: list[BudgetSummaryItem] = []
    for r in rows:
        spent = int(r["spent_cents"])
        budget = int(r["monthly_budget_cents"])
        results.append(
            BudgetSummaryItem(
                category_id=int(r["category_id"]),
                category_name=str(r["category_name"]),
                monthly_budget_cents=budget,
                spent_cents=spent,
                remaining_cents=budget - spent,
            )
        )
    return results