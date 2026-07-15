# Personal Dev Digest

A FastAPI web application that aggregates and displays top stories from **Hacker News** and tech articles from **TechCrunch**. It parses RSS feeds and JSON APIs, caches them in a local **SQLite** database via an asynchronous SQLAlchemy manager, and presents them in a beautiful, responsive **Tailwind CSS dark-mode dashboard**.

It includes support for **Docker containerization**, **Mailhog SMTP testing**, and is optimized for serverless **Google Cloud Run** execution using **Google Cloud Scheduler** triggers.

---

## 🚀 Features

- **Multi-Source Aggregation**: Fetches the top 15 stories from the Hacker News public API and parses the TechCrunch RSS feed.
- **Deduplication & Upserts**: Leverages SQLite's native `ON CONFLICT DO UPDATE` query dialect to prevent duplicate records and update details (e.g. HN scores) in place.
- **Tailwind CSS Dark Dashboard**: A premium, responsive glassmorphism UI with real-time text filtering, source tabs, score sorting, skeleton loaders, and a manual "Sync Now" button.
- **Daily HTML Newsletter**: Formats stories from the last 24 hours into a clean, modern HTML newsletter layout and dispatches it via SMTP.
- **Containerized Development & Deployment**: Runs with single-command Docker Compose local execution and Mailhog mock testing.
- **Cloud Run Optimized**: Supports a serverless configuration flag (`ENABLE_BACKGROUND_WORKER=false`) to disable background threads, allowing Cloud Run to scale to zero and be driven by Cloud Scheduler triggers.

---

## 📁 Project Structure

```text
personal-digest/
├── app/
│   ├── templates/
│   │   ├── dashboard.html      # Tailwind CSS Dashboard Template
│   │   └── email_template.html  # Responsive HTML Email Newsletter Template
│   ├── database.py             # SQLite connection & Async Session engine
│   ├── main.py                 # FastAPI App endpoints & Lifespan configuration
│   ├── models.py               # SQLAlchemy schema models (DigestItem)
│   ├── schemas.py              # Pydantic schemas for verification/responses
│   └── worker.py               # HN/TC Scrapers, SMTP Sender, & Background tasks
├── tests/
│   ├── conftest.py             # Pytest setups, memory DB, & HTTP mocks
│   ├── test_api.py             # API endpoints router tests
│   ├── test_db.py              # Database operations CRUD tests
│   ├── test_email.py           # Email formatting and SMTP delivery tests
│   └── test_worker.py          # Feed scrapers and database upsert tests
├── .gitignore
├── Dockerfile                  # Container packaging setup
├── docker-compose.yml          # Container configuration (App + Mailhog)
├── pytest.ini                  # Pytest async and path settings
└── requirements.txt            # Python project dependencies
```

---

## 🐳 Running Locally with Docker Compose

To test the application locally with a mock email setup (no logins needed):

1. **Start the Container Suite**:
   ```bash
   docker-compose up --build -d
   ```
2. **Access the Web Dashboard**:
   Open [http://127.0.0.1:8088](http://127.0.0.1:8088) in your browser.
3. **Access Mailhog (Email Viewer)**:
   Open [http://127.0.0.1:8025](http://127.0.0.1:8025) in your browser.
4. **Trigger a Test Email**:
   Execute the following command to compile the last 24 hours of digest data and email it to the mock server:
   ```bash
   curl -X POST http://127.0.0.1:8088/api/digest/send-test-email
   ```
   Now inspect the Mailhog dashboard, and you will see the beautifully formatted HTML digest newsletter!

---

## ☁️ Deploying to Google Cloud Run (Free / Cheap)

Since Cloud Run scales instances down to zero CPU when idle, continuous background loops will sleep. To solve this, deploy the container without background threads and trigger updates via Google Cloud Scheduler.

### 1. Build and Push the Container
```bash
# Set your GCP Project ID
export PROJECT_ID="your-gcp-project-id"

# Build the container
docker build -t gcr.io/$PROJECT_ID/personal-digest .

# Push to Container Registry
docker push gcr.io/$PROJECT_ID/personal-digest
```

### 2. Deploy to Cloud Run
Deploy the service. Ensure you set `ENABLE_BACKGROUND_WORKER=false` to disable internal background threads:
```bash
gcloud run deploy personal-digest \
  --image gcr.io/$PROJECT_ID/personal-digest \
  --platform managed \
  --allow-unauthenticated \
  --set-env-vars ENABLE_BACKGROUND_WORKER=false,TIMEZONE=Europe/London,EMAIL_TO=your-email@example.com \
  --max-instances 1
```

> [!TIP]
> **Database Persistence**: To persist the SQLite database, you can mount a **Google Cloud Storage (GCS) bucket** as a volume at `/data` via the Cloud Run console or CLI. Ensure the container has permissions to write to that GCS bucket. Alternatively, you can configure a PostgreSQL database by providing the `DATABASE_URL` environment variable pointing to a free-tier Cloud PostgreSQL database.

### 3. Setup Google Cloud Scheduler (100% Free)
Set up two Cloud Scheduler HTTP jobs to drive the application:

1. **Hourly Scraper Feed Sync**:
   - **Frequency**: `0 * * * *` (Every hour)
   - **Target**: HTTP POST
   - **URL**: `https://[YOUR_CLOUD_RUN_URL]/api/digest/fetch`
2. **Daily Morning Email Digest**:
   - **Frequency**: `0 8 * * *` (Daily at 8:00 AM)
   - **Target**: HTTP POST
   - **URL**: `https://[YOUR_CLOUD_RUN_URL]/api/digest/send-daily-email`
   - **Timezone**: Set to your local timezone (e.g. `Europe/London`).

---

## 🛠️ Local Development (No Docker)

### Setup dependencies
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### Run the app
```bash
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8088 --reload
```

---

## 🧪 Running the Tests
Execute the tests locally within the virtual environment:
```bash
.venv/bin/python -m pytest -v
```
All tests run against a mock-configured, in-memory SQLite database (`sqlite+aiosqlite:///:memory:`).
