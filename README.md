# AI Expense Tracker

A personal expense tracking and budgeting web application built with **FastAPI**, **SQLite**, **Vanilla HTML/CSS/JavaScript**, and **Google Gemini** (`google-genai`) for AI-powered spending insights.

## Features

- **Expense Management**: Add, edit, delete, and filter expenses by month (`GET`/`POST`/`PUT`/`DELETE /expenses`).
- **Monthly Budgets**: Set or update monthly budgets (`POST`/`GET /budget`) and track spent vs. remaining amounts (`GET /analytics/budget`).
- **Spending Analytics**: All-time totals, category breakdown with an HTML5 `<canvas>` bar chart, and monthly spending history.
- **AI Spending Insights**: Generates concise spending observations and saving suggestions using `gemini-2.5-flash` (`GET /ai-insight`).

## Project Structure

```text
AI-Expense-Tracker/
├── main.py              # FastAPI backend, SQLite persistence, analytics & Gemini endpoints
├── test_main.py         # Automated API tests
├── requirements.txt     # Python dependencies
├── .gitignore
└── frontend/
    ├── index.html       # UI markup
    ├── style.css        # Responsive styles and accessible validation states
    └── script.js        # API integration, chart rendering, and form validation
```

## Setup & Run

1. **Create and activate a virtual environment**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**:
   Create a `.env` file in the project root:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```

4. **Start the server**:
   ```bash
   uvicorn main:app --reload
   ```
   - API docs: http://127.0.0.1:8000/docs
   - Web UI (served by FastAPI): http://127.0.0.1:8000/app/
   - Or open `frontend/index.html` with Live Server (`http://127.0.0.1:5500`).

## Running Tests

```bash
python -m unittest test_main.py -v
```
