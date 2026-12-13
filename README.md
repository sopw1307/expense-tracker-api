# Expense Tracker API

A RESTful Personal Expense & Budget Tracker API built with **FastAPI**, **Pydantic**, and **SQLite**, tested with **pytest**.

## Features
- Create and list budget categories (`POST /categories`, `GET /categories`) with uniqueness and budget constraints.
- Record and list transactions (`POST /transactions`, `GET /transactions`) linked to categories via foreign keys.
- View budget summary breakdowns (`GET /budgets/summary`).
- Monetary values stored as integer cents to avoid floating-point rounding issues.
- SQLite integrity errors mapped cleanly to HTTP status codes (`400`, `409`).

## Project Structure
```text
expense-tracker-api/
├── app/
│   ├── __init__.py
│   ├── db.py
│   ├── main.py
│   └── schemas.py
├── tests/
│   ├── __init__.py
│   └── test_api.py
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt



## Setup and Running Locally
python3 -m venv .venv
source .venv/bin/activate

## Install dependencies
pip install -r requirements.txt

## Start Development Server
uvicorn app.main:app --reload

## Running Tests
pytest -v
