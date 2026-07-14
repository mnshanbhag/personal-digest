# Personal Dev Digest

A FastAPI web application that aggregates and displays top stories from **Hacker News** and tech articles from **TechCrunch**. It parses RSS feeds and JSON APIs, caches them in a local **SQLite** database via an asynchronous SQLAlchemy manager, runs an hourly background sync, and presents them in a beautiful, responsive **Tailwind CSS dark-mode dashboard**.

---

## 🚀 Features

- **Multi-Source Aggregation**: Fetches the top 15 stories from the Hacker News public API and parses the TechCrunch RSS feed.
- **Hourly Background Scraper**: Scrapes both feeds in the background every hour to keep the digest up to date.
- **Deduplication & Upserts**: Leverages SQLite's native `ON CONFLICT DO UPDATE` query dialect to prevent duplicate records and update details (e.g. HN scores) in place.
- **Tailwind CSS Dark Dashboard**: A premium, responsive glassmorphism UI with real-time text filtering, source tabs, score sorting, skeleton loaders, and a manual "Sync Now" button.
- **Pytest Suite**: Complete unit and integration test suite covering database CRUD, scrapers, and FastAPI router endpoints under mocked external dependencies.

---

## 📁 Project Structure

```text
personal-digest/
├── app/
│   ├── templates/
│   │   └── dashboard.html    # Tailwind CSS Dashboard Template
│   ├── database.py           # SQLite connection & Async Session engine
│   ├── main.py               # FastAPI App endpoints & Lifespan configuration
│   ├── models.py             # SQLAlchemy schema models (DigestItem)
│   ├── schemas.py            # Pydantic schemas for verification/responses
│   └── worker.py             # HN/TC Scrapers & background scheduler loop
├── tests/
│   ├── conftest.py           # Pytest setups, memory DB, & HTTP monkeypatch mocks
│   ├── test_api.py           # API endpoints router tests
│   ├── test_db.py            # Database operations CRUD tests
│   └── test_worker.py        # Feed scrapers and database upsert tests
├── .gitignore
├── pytest.ini                # Pytest async and path settings
└── requirements.txt          # Python project dependencies
```

---

## 🛠️ Getting Started

### Prerequisites
- Python 3.10+ installed on your system.

### 1. Setup Environment & Dependencies
Initialize a virtual environment and install the required dependencies:
```bash
# Create virtual environment
python3 -m venv .venv

# Install packages
.venv/bin/pip install -r requirements.txt
```

### 2. Run the Application
Start the FastAPI server on port `8080`:
```bash
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```
Once started, open your browser and navigate to:
👉 **[http://127.0.0.1:8080](http://127.0.0.1:8080)**

---

## 📡 API Endpoints

- **`GET /`**: Renders the frontend dark-mode dashboard.
- **`GET /api/digest`**: Fetches the aggregated tech stories list.
  - **Query Parameters**:
    - `source` (Optional string: `"Hacker News"` | `"TechCrunch"`)
    - `search` (Optional string: filters titles case-insensitively)
    - `sort_by` (Optional string: `"published_at"` for newest first, or `"score"` for top HN stories)
    - `limit` (Optional integer, default: `30`)
- **`GET /api/digest/stats`**: Returns summary counts of stories fetched per source and last synchronization timestamp.
- **`POST /api/digest/fetch`**: Triggers an immediate manual sync job from external services.

---

## 🧪 Running the Tests
Execute the tests locally within the virtual environment:
```bash
.venv/bin/python -m pytest -v
```
All tests run against a mock-configured, in-memory SQLite database (`sqlite+aiosqlite:///:memory:`).
