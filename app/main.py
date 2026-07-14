import asyncio
import os
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import engine, Base, get_db
from app.models import DigestItem
from app.schemas import DigestItemResponse, DigestStats
from app.worker import run_sync_job, run_hourly_worker

# Determine absolute path for templates directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize Database Tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    # Start Hourly Background Worker
    bg_task = asyncio.create_task(run_hourly_worker())
    
    yield
    
    # Cancel background worker on shutdown
    bg_task.cancel()
    try:
        await bg_task
    except asyncio.CancelledError:
        pass

app = FastAPI(
    title="Personal Dev Digest API",
    description="Fetches and displays top stories from Hacker News and TechCrunch",
    version="1.0.0",
    lifespan=lifespan
)

# Set up templates
templates = Jinja2Templates(directory=TEMPLATES_DIR)

@app.get("/", response_class=HTMLResponse)
async def get_dashboard(request: Request):
    """Render the dashboard HTML interface."""
    return templates.TemplateResponse(request=request, name="dashboard.html")

@app.get("/api/digest", response_model=list[DigestItemResponse])
async def get_digest(
    source: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = "published_at",
    limit: int = 30,
    offset: int = 0,
    db: AsyncSession = Depends(get_db)
):
    """Retrieve digested tech stories with filtering, search, and pagination."""
    query = select(DigestItem)
    
    # Filter by source
    if source:
        query = query.where(DigestItem.source == source)
        
    # Filter by title search
    if search:
        query = query.where(DigestItem.title.ilike(f"%{search}%"))
        
    # Sorting logic
    if sort_by == "score":
        # Sort by score descending, then by pub date descending
        query = query.order_by(DigestItem.score.desc(), DigestItem.published_at.desc())
    else:
        # Default: newest first
        query = query.order_by(DigestItem.published_at.desc())
        
    # Limit & Pagination
    query = query.limit(limit).offset(offset)
    
    result = await db.execute(query)
    items = result.scalars().all()
    return items

@app.get("/api/digest/stats", response_model=DigestStats)
async def get_stats(db: AsyncSession = Depends(get_db)):
    """Retrieve summary stats for stories fetched."""
    # Count Total Items
    total_res = await db.execute(select(func.count(DigestItem.id)))
    total_count = total_res.scalar() or 0
    
    # Count Hacker News Items
    hn_res = await db.execute(select(func.count(DigestItem.id)).where(DigestItem.source == "Hacker News"))
    hn_count = hn_res.scalar() or 0
    
    # Count TechCrunch Items
    tc_res = await db.execute(select(func.count(DigestItem.id)).where(DigestItem.source == "TechCrunch"))
    tc_count = tc_res.scalar() or 0
    
    # Get Last Sync Timestamp
    last_fetched_res = await db.execute(select(func.max(DigestItem.created_at)))
    last_fetched = last_fetched_res.scalar()
    
    return {
        "total_count": total_count,
        "hn_count": hn_count,
        "tc_count": tc_count,
        "last_fetched": last_fetched
    }

@app.post("/api/digest/fetch")
async def trigger_fetch():
    """Trigger manual update from external APIs."""
    try:
        upserted_count = await run_sync_job()
        return {"status": "success", "upserted_count": upserted_count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Sync failed: {str(e)}")
