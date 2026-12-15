from datetime import datetime
import os
import sqlite3
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from google import genai
from pydantic import BaseModel, Field, field_validator

load_dotenv()


def get_db_path() -> str:
    return os.getenv("EXPENSES_DB_PATH", "expenses.db")


def get_genai_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GEMINI_API_KEY is not configured on the server.",
        )
    return genai.Client(api_key=api_key)


app = FastAPI(title="AI Expense Tracker")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =========================
# DATA MODELS
# =========================


class Expense(BaseModel):
    amount: float = Field(..., gt=0, description="Expense amount must be greater than 0")
    category: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1, max_length=500)
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("category", "description")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace")
        return cleaned

    @field_validator("date")
    @classmethod
    def validate_calendar_date(cls, value: str) -> str:
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("Date must be a valid YYYY-MM-DD calendar date") from exc
        return value


class Budget(BaseModel):
    amount: float = Field(..., gt=0, description="Budget amount must be greater than 0")
    month: str = Field(..., pattern=r"^\d{4}-\d{2}$")

    @field_validator("month")
    @classmethod
    def validate_month(cls, value: str) -> str:
        try:
            datetime.strptime(value, "%Y-%m")
        except ValueError as exc:
            raise ValueError("Month must be in YYYY-MM format") from exc
        return value


# =========================
# DATABASE CONNECTION
# =========================


def get_db_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(get_db_path())
    connection.row_factory = sqlite3.Row
    return connection


def create_table() -> None:
    connection = get_db_connection()
    try:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                date TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL,
                month TEXT NOT NULL UNIQUE
            )
            """
        )

        connection.commit()
    finally:
        connection.close()


create_table()


# =========================
# HOME
# =========================


@app.get("/")
def home():
    return {"message": "AI Expense Tracker API is working!"}


# =========================
# EXPENSE APIs
# =========================


@app.get("/expenses")
def get_expenses(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    category: Optional[str] = Query(default=None, min_length=1),
):
    connection = get_db_connection()
    try:
        query = "SELECT * FROM expenses"
        conditions = []
        params: list[str] = []

        if month:
            conditions.append("strftime('%Y-%m', date) = ?")
            params.append(month)
        if category:
            conditions.append("category = ?")
            params.append(category.strip())

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY date DESC, id DESC"
        expenses = connection.execute(query, params).fetchall()
        return [dict(expense) for expense in expenses]
    finally:
        connection.close()


@app.post("/expenses", status_code=status.HTTP_201_CREATED)
def create_expense(expense: Expense):
    connection = get_db_connection()
    try:
        cursor = connection.execute(
            """
            INSERT INTO expenses (amount, category, description, date)
            VALUES (?, ?, ?, ?)
            """,
            (expense.amount, expense.category, expense.description, expense.date),
        )
        connection.commit()
        return {"id": cursor.lastrowid, **expense.model_dump()}
    finally:
        connection.close()


@app.delete("/expenses/{expense_id}")
def delete_expense(expense_id: int):
    connection = get_db_connection()
    try:
        cursor = connection.execute(
            "DELETE FROM expenses WHERE id = ?",
            (expense_id,),
        )
        connection.commit()
        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Expense not found",
            )
        return {"message": "Expense deleted successfully"}
    finally:
        connection.close()


@app.put("/expenses/{expense_id}")
def update_expense(expense_id: int, expense: Expense):
    connection = get_db_connection()
    try:
        cursor = connection.execute(
            """
            UPDATE expenses
            SET amount = ?, category = ?, description = ?, date = ?
            WHERE id = ?
            """,
            (
                expense.amount,
                expense.category,
                expense.description,
                expense.date,
                expense_id,
            ),
        )
        connection.commit()
        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Expense not found",
            )
        return {
            "message": "Expense updated successfully",
            "expense": {"id": expense_id, **expense.model_dump()},
        }
    finally:
        connection.close()


# =========================
# BUDGET APIs
# =========================


@app.post("/budget")
def create_or_update_budget(budget: Budget):
    connection = get_db_connection()
    try:
        connection.execute(
            """
            INSERT INTO budgets (amount, month)
            VALUES (?, ?)
            ON CONFLICT(month) DO UPDATE SET amount = excluded.amount
            """,
            (budget.amount, budget.month),
        )
        connection.commit()
        saved = connection.execute(
            "SELECT * FROM budgets WHERE month = ?",
            (budget.month,),
        ).fetchone()
        return dict(saved)
    finally:
        connection.close()


@app.get("/budget")
def get_budget():
    connection = get_db_connection()
    try:
        budgets = connection.execute(
            "SELECT * FROM budgets ORDER BY month DESC"
        ).fetchall()
        return [dict(budget) for budget in budgets]
    finally:
        connection.close()


# =========================
# ANALYTICS APIs
# =========================


@app.get("/analytics/total")
def get_total_spending(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
):
    connection = get_db_connection()
    try:
        if month:
            result = connection.execute(
                "SELECT SUM(amount) AS total FROM expenses WHERE strftime('%Y-%m', date) = ?",
                (month,),
            ).fetchone()
        else:
            result = connection.execute(
                "SELECT SUM(amount) AS total FROM expenses"
            ).fetchone()

        return {"total": float(result["total"] or 0)}
    finally:
        connection.close()


@app.get("/analytics/category")
def get_category_spending(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
):
    connection = get_db_connection()
    try:
        if month:
            results = connection.execute(
                """
                SELECT category, SUM(amount) AS total
                FROM expenses
                WHERE strftime('%Y-%m', date) = ?
                GROUP BY category
                ORDER BY total DESC
                """,
                (month,),
            ).fetchall()
        else:
            results = connection.execute(
                """
                SELECT category, SUM(amount) AS total
                FROM expenses
                GROUP BY category
                ORDER BY total DESC
                """
            ).fetchall()

        return [dict(result) for result in results]
    finally:
        connection.close()


@app.get("/analytics/monthly")
def get_monthly_spending():
    connection = get_db_connection()
    try:
        results = connection.execute(
            """
            SELECT strftime('%Y-%m', date) AS month,
                   SUM(amount) AS total
            FROM expenses
            GROUP BY month
            ORDER BY month ASC
            """
        ).fetchall()
        return [dict(result) for result in results]
    finally:
        connection.close()


@app.get("/analytics/budget")
def get_budget_analytics(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
):
    connection = get_db_connection()
    try:
        target_month = month
        if not target_month:
            current_month = datetime.now().strftime("%Y-%m")
            current_budget = connection.execute(
                "SELECT month FROM budgets WHERE month = ?",
                (current_month,),
            ).fetchone()
            if current_budget:
                target_month = current_budget["month"]
            else:
                latest_budget = connection.execute(
                    "SELECT month FROM budgets ORDER BY month DESC LIMIT 1"
                ).fetchone()
                target_month = latest_budget["month"] if latest_budget else current_month

        budget_row = connection.execute(
            "SELECT amount FROM budgets WHERE month = ?",
            (target_month,),
        ).fetchone()
        spent_row = connection.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS spent
            FROM expenses
            WHERE strftime('%Y-%m', date) = ?
            """,
            (target_month,),
        ).fetchone()

        has_budget = budget_row is not None
        budget_amount = float(budget_row["amount"]) if budget_row else 0.0
        spent_amount = float(spent_row["spent"]) if spent_row else 0.0
        remaining_amount = budget_amount - spent_amount

        return {
            "month": target_month,
            "budget": budget_amount,
            "spent": spent_amount,
            "remaining": remaining_amount,
            "has_budget": has_budget,
        }
    finally:
        connection.close()


def get_spending_summary(month: Optional[str] = None) -> list[dict]:
    connection = get_db_connection()
    try:
        if month:
            results = connection.execute(
                """
                SELECT category, SUM(amount) AS total
                FROM expenses
                WHERE strftime('%Y-%m', date) = ?
                GROUP BY category
                ORDER BY total DESC
                """,
                (month,),
            ).fetchall()
        else:
            results = connection.execute(
                """
                SELECT category, SUM(amount) AS total
                FROM expenses
                GROUP BY category
                ORDER BY total DESC
                """
            ).fetchall()
        return [dict(result) for result in results]
    finally:
        connection.close()


# =========================
# AI INSIGHTS APIs
# =========================


@app.get("/ai-insight")
def ai_insight(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
):
    spending = get_spending_summary(month=month)
    if not spending:
        return {
            "insight": "No expenses recorded yet. Add a few expenses to generate AI spending insights."
        }

    client = get_genai_client()
    scope_label = f"for {month}" if month else "across all recorded expenses"
    prompt = f"""
You are a personal finance assistant.

Analyze this user's expense data ({scope_label}):

{spending}

Give:
1. The highest spending category.
2. One observation about the spending.
3. Two simple suggestions to reduce unnecessary spending.

Keep the answer short and beginner-friendly.
"""

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return {"insight": response.text or "No insight was returned by the AI model."}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to generate AI insight: {exc}",
        ) from exc


@app.get("/ai-test")
def ai_test():
    client = get_genai_client()
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents="Say hello to my AI Expense Tracker in one short sentence.",
        )
        return {"message": response.text}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI test failed: {exc}",
        ) from exc


frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
if os.path.isdir(frontend_dir):
    app.mount("/app", StaticFiles(directory=frontend_dir, html=True), name="frontend")