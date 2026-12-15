import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import main


class ExpenseTrackerAPITest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_expenses.db")
        self.old_db_path = os.environ.get("EXPENSES_DB_PATH")
        os.environ["EXPENSES_DB_PATH"] = self.db_path
        main.create_table()
        self.client = TestClient(main.app)

    def tearDown(self):
        if self.old_db_path is None:
            os.environ.pop("EXPENSES_DB_PATH", None)
        else:
            os.environ["EXPENSES_DB_PATH"] = self.old_db_path
        self.temp_dir.cleanup()

    def test_home_and_empty_state(self):
        home_res = self.client.get("/")
        self.assertEqual(home_res.status_code, 200)
        self.assertIn("message", home_res.json())

        ui_res = self.client.get("/app/")
        self.assertEqual(ui_res.status_code, 200)
        self.assertIn("AI Expense Tracker", ui_res.text)

        budget_res = self.client.get("/analytics/budget")
        self.assertEqual(budget_res.status_code, 200)
        budget_data = budget_res.json()
        self.assertEqual(budget_data["budget"], 0.0)
        self.assertEqual(budget_data["spent"], 0.0)
        self.assertEqual(budget_data["remaining"], 0.0)
        self.assertFalse(budget_data["has_budget"])

        insight_res = self.client.get("/ai-insight")
        self.assertEqual(insight_res.status_code, 200)
        self.assertIn("No expenses recorded yet", insight_res.json()["insight"])

    def test_expense_crud_and_validation(self):
        create_res = self.client.post(
            "/expenses",
            json={
                "amount": 250.5,
                "category": "Food",
                "description": "Lunch",
                "date": "2026-12-15",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        created = create_res.json()
        expense_id = created["id"]
        self.assertEqual(created["amount"], 250.5)

        list_res = self.client.get("/expenses")
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()), 1)

        update_res = self.client.put(
            f"/expenses/{expense_id}",
            json={
                "amount": 300.0,
                "category": "Food",
                "description": "Team lunch",
                "date": "2026-12-15",
            },
        )
        self.assertEqual(update_res.status_code, 200)
        self.assertEqual(update_res.json()["expense"]["amount"], 300.0)

        delete_res = self.client.delete(f"/expenses/{expense_id}")
        self.assertEqual(delete_res.status_code, 200)

        missing_delete = self.client.delete(f"/expenses/{expense_id}")
        self.assertEqual(missing_delete.status_code, 404)

        missing_update = self.client.put(
            f"/expenses/{expense_id}",
            json={
                "amount": 100.0,
                "category": "Other",
                "description": "Missing",
                "date": "2026-12-15",
            },
        )
        self.assertEqual(missing_update.status_code, 404)

        invalid_res = self.client.post(
            "/expenses",
            json={
                "amount": -10,
                "category": " ",
                "description": "Bad",
                "date": "2026-99-99",
            },
        )
        self.assertEqual(invalid_res.status_code, 422)

    def test_budget_upsert_and_analytics(self):
        self.client.post(
            "/expenses",
            json={
                "amount": 1200,
                "category": "Food",
                "description": "Groceries",
                "date": "2026-12-02",
            },
        )
        self.client.post(
            "/expenses",
            json={
                "amount": 800,
                "category": "Transport",
                "description": "Metro pass",
                "date": "2026-12-03",
            },
        )
        self.client.post(
            "/expenses",
            json={
                "amount": 500,
                "category": "Shopping",
                "description": "Books",
                "date": "2026-11-20",
            },
        )

        budget_create = self.client.post(
            "/budget",
            json={"amount": 5000, "month": "2026-12"},
        )
        self.assertEqual(budget_create.status_code, 200)

        budget_update = self.client.post(
            "/budget",
            json={"amount": 6000, "month": "2026-12"},
        )
        self.assertEqual(budget_update.status_code, 200)
        self.assertEqual(budget_update.json()["amount"], 6000.0)

        budgets = self.client.get("/budget").json()
        self.assertEqual(len(budgets), 1)

        analytics = self.client.get("/analytics/budget?month=2026-12").json()
        self.assertEqual(analytics["budget"], 6000.0)
        self.assertEqual(analytics["spent"], 2000.0)
        self.assertEqual(analytics["remaining"], 4000.0)
        self.assertTrue(analytics["has_budget"])

        total = self.client.get("/analytics/total").json()
        self.assertEqual(total["total"], 2500.0)

        categories = self.client.get("/analytics/category").json()
        self.assertEqual(categories[0]["category"], "Food")
        self.assertEqual(categories[0]["total"], 1200.0)

        monthly = self.client.get("/analytics/monthly").json()
        self.assertEqual(len(monthly), 2)

        filtered_expenses = self.client.get("/expenses?month=2026-12").json()
        self.assertEqual(len(filtered_expenses), 2)

    def test_ai_insight_mocked_and_missing_key(self):
        self.client.post(
            "/expenses",
            json={
                "amount": 400,
                "category": "Food",
                "description": "Dinner",
                "date": "2026-12-10",
            },
        )

        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = SimpleNamespace(
            text="Food is your top category."
        )
        with patch.object(main, "get_genai_client", return_value=mock_client):
            res = self.client.get("/ai-insight")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["insight"], "Food is your top category.")

        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            err_res = self.client.get("/ai-insight")
            self.assertEqual(err_res.status_code, 503)


if __name__ == "__main__":
    unittest.main()
