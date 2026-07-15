import asyncio
import calendar
import logging
import os
import smtplib
import time
import zoneinfo
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import feedparser
import httpx
from jinja2 import Environment, FileSystemLoader
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.database import AsyncSessionLocal
from app.models import DigestItem

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("digest_worker")

HN_TOP_STORIES_URL = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM_URL_TEMPLATE = "https://hacker-news.firebaseio.com/v0/item/{id}.json"
TECHCRUNCH_FEED_URL = "https://techcrunch.com/feed/"

# Set up Jinja2 environment for email template rendering
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
jinja_env = Environment(loader=FileSystemLoader(TEMPLATES_DIR))

async def fetch_hn_story(client: httpx.AsyncClient, story_id: int) -> dict:
    """Fetch details for a single Hacker News story."""
    try:
        response = await client.get(HN_ITEM_URL_TEMPLATE.format(id=story_id), timeout=10.0)
        if response.status_code != 200:
            logger.warning(f"Failed to fetch HN item {story_id}: Status {response.status_code}")
            return None
        
        data = response.json()
        if not data or data.get("type") != "story":
            return None
        
        # Get publish time
        pub_time = data.get("time")
        if pub_time:
            published_at = datetime.utcfromtimestamp(pub_time)
        else:
            published_at = datetime.utcnow()

        # Handle empty/missing URL (e.g. Ask HN text posts)
        url = data.get("url") or f"https://news.ycombinator.com/item?id={story_id}"

        return {
            "source": "Hacker News",
            "external_id": str(story_id),
            "title": data.get("title", "Untitled Story"),
            "url": url,
            "author": data.get("by", "unknown"),
            "score": data.get("score", 0),
            "published_at": published_at,
        }
    except Exception as e:
        logger.error(f"Error fetching HN item {story_id}: {e}")
        return None

async def fetch_hacker_news_stories(limit: int = 15) -> list[dict]:
    """Fetch the top 15 stories from Hacker News."""
    logger.info("Fetching top stories from Hacker News...")
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(HN_TOP_STORIES_URL, timeout=10.0)
            if response.status_code != 200:
                logger.error(f"Failed to fetch HN top stories: Status {response.status_code}")
                return []
            
            story_ids = response.json()[:limit]
            tasks = [fetch_hn_story(client, sid) for sid in story_ids]
            results = await asyncio.gather(*tasks)
            
            # Filter out None results
            stories = [r for r in results if r is not None]
            logger.info(f"Successfully fetched {len(stories)} stories from Hacker News")
            return stories
        except Exception as e:
            logger.error(f"Error fetching Hacker News stories: {e}")
            return []

def parse_tc_feed(xml_content: str) -> list[dict]:
    """Synchronous parsing of TechCrunch feed content."""
    feed = feedparser.parse(xml_content)
    parsed_items = []
    
    for entry in feed.entries:
        # Parse published date
        struct_time = entry.get("published_parsed")
        if struct_time:
            try:
                epoch = calendar.timegm(struct_time)
                published_at = datetime.utcfromtimestamp(epoch)
            except Exception:
                published_at = datetime.utcnow()
        else:
            published_at = datetime.utcnow()

        # Extract external ID (fallback to link if id is missing)
        ext_id = entry.get("id") or entry.get("link")
        if not ext_id:
            continue

        # Extract author
        author = entry.get("author") or entry.get("dc_creator", "TechCrunch")

        parsed_items.append({
            "source": "TechCrunch",
            "external_id": str(ext_id),
            "title": entry.get("title", "Untitled Article"),
            "url": entry.get("link", ""),
            "author": author,
            "score": 0,  # TechCrunch articles don't have scores
            "published_at": published_at,
        })
    return parsed_items

async def fetch_techcrunch_rss() -> list[dict]:
    """Fetch and parse TechCrunch RSS feed articles."""
    logger.info("Fetching RSS feed from TechCrunch...")
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(TECHCRUNCH_FEED_URL, timeout=15.0)
            if response.status_code != 200:
                logger.error(f"Failed to fetch TechCrunch RSS: Status {response.status_code}")
                return []
            
            # Run feedparser synchronously in a threadpool to not block the event loop
            items = await asyncio.to_thread(parse_tc_feed, response.text)
            logger.info(f"Successfully parsed {len(items)} articles from TechCrunch RSS")
            return items
        except Exception as e:
            logger.error(f"Error fetching TechCrunch RSS: {e}")
            return []

async def upsert_digest_items(session, items: list[dict]) -> int:
    """Upsert list of items into the SQLite database. Returns count of operations."""
    if not items:
        return 0
    
    count = 0
    for item in items:
        try:
            # Construct SQLite upsert statement
            stmt = sqlite_insert(DigestItem).values(item)
            stmt = stmt.on_conflict_do_update(
                index_elements=["source", "external_id"],
                set_={
                    "title": stmt.excluded.title,
                    "url": stmt.excluded.url,
                    "author": stmt.excluded.author,
                    "score": stmt.excluded.score,
                    "published_at": stmt.excluded.published_at,
                }
            )
            await session.execute(stmt)
            count += 1
        except Exception as e:
            logger.error(f"Failed to upsert item {item.get('title')}: {e}")
            
    await session.commit()
    return count

async def run_sync_job() -> int:
    """Execute the full scraping and synchronization job."""
    logger.info("Starting synchronization job...")
    
    # Run scrapes in parallel
    hn_task = fetch_hacker_news_stories(limit=15)
    tc_task = fetch_techcrunch_rss()
    
    hn_stories, tc_articles = await asyncio.gather(hn_task, tc_task)
    all_items = hn_stories + tc_articles
    
    async with AsyncSessionLocal() as session:
        upserted_count = await upsert_digest_items(session, all_items)
        
    logger.info(f"Sync job complete. Total items processed/upserted: {upserted_count}")
    return upserted_count

async def run_hourly_worker():
    """Background task running every hour to fetch updates."""
    logger.info("Hourly background worker started")
    while True:
        try:
            await run_sync_job()
        except asyncio.CancelledError:
            logger.info("Hourly worker cancelled")
            break
        except Exception as e:
            logger.error(f"Unhandled error in hourly background worker: {e}")
        
        # Sleep for an hour
        logger.info("Worker sleeping for 3600 seconds...")
        await asyncio.sleep(3600)

async def send_daily_email_digest(session) -> dict:
    """Compile digest stories from the last 24 hours and send them via SMTP."""
    logger.info("Compiling daily digest email...")
    
    # Calculate 24 hour cutoff
    cutoff = datetime.utcnow() - timedelta(hours=24)
    
    # Query database for matching items
    query = select(DigestItem).where(DigestItem.published_at >= cutoff).order_by(DigestItem.published_at.desc())
    res = await session.execute(query)
    items = res.scalars().all()
    
    hn_stories = [item for item in items if item.source == "Hacker News"]
    tc_articles = [item for item in items if item.source == "TechCrunch"]
    
    # Sort HN stories by score for the email newsletter format
    hn_stories = sorted(hn_stories, key=lambda x: x.score or 0, reverse=True)
    
    # Load and render template
    template = jinja_env.get_template("email_template.html")
    date_str = datetime.now().strftime("%B %d, %Y")
    html_content = template.render(
        date_str=date_str,
        hn_stories=hn_stories,
        tc_articles=tc_articles,
        total_count=len(items),
        hn_count=len(hn_stories),
        tc_count=len(tc_articles)
    )
    
    # Configure mail values
    email_to = os.getenv("EMAIL_TO", "digest@example.com")
    email_from = os.getenv("EMAIL_FROM", "dev-digest@example.com")
    smtp_host = os.getenv("SMTP_HOST", "mailhog")
    smtp_port = int(os.getenv("SMTP_PORT", "1025"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_pwd = os.getenv("SMTP_PASSWORD")
    
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"Daily Dev Digest - {date_str}"
    msg["From"] = email_from
    msg["To"] = email_to
    msg.attach(MIMEText(html_content, "html"))
    
    # Save draft locally for development/debugging purposes
    try:
        draft_dir = "/data" if os.path.exists("/data") else BASE_DIR
        draft_path = os.path.join(draft_dir, "last_email_digest.html")
        with open(draft_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        logger.info(f"Local digest draft saved to {draft_path}")
    except Exception as e:
        logger.warning(f"Could not save local digest draft: {e}")

    # Connect and send via SMTP
    def smtp_send_task():
        logger.info(f"Connecting to SMTP server at {smtp_host}:{smtp_port}...")
        if smtp_port == 465:
            server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10.0)
        else:
            server = smtplib.SMTP(smtp_host, smtp_port, timeout=10.0)
            if smtp_port == 587:
                server.starttls()
        
        if smtp_user and smtp_pwd:
            server.login(smtp_user, smtp_pwd)
            
        server.sendmail(email_from, [email_to], msg.as_string())
        server.quit()
        logger.info("Daily digest email dispatched successfully!")

    # Run blocking SMTP work in executor
    await asyncio.to_thread(smtp_send_task)
    
    return {
        "status": "success",
        "recipient": email_to,
        "total_items": len(items),
        "hn_count": len(hn_stories),
        "tc_count": len(tc_articles)
    }

async def run_daily_email_worker():
    """Background task loop that sleeps until 8:00 AM local time, then triggers the email digest."""
    logger.info("Daily email background worker starting...")
    tz_name = os.getenv("TIMEZONE", "Europe/London")
    try:
        tz = zoneinfo.ZoneInfo(tz_name)
    except Exception as e:
        logger.warning(f"Invalid TIMEZONE '{tz_name}', falling back to Europe/London. Error: {e}")
        tz = zoneinfo.ZoneInfo("Europe/London")
        
    while True:
        try:
            now = datetime.now(tz)
            # Target is 8:00 AM today
            target = now.replace(hour=8, minute=0, second=0, microsecond=0)
            if now >= target:
                # Past 8:00 AM today, schedule for 8:00 AM tomorrow
                target += timedelta(days=1)
                
            seconds_to_wait = (target - now).total_seconds()
            logger.info(f"Daily email worker sleeping for {seconds_to_wait:.1f} seconds until next email at {target}")
            await asyncio.sleep(seconds_to_wait)
            
            logger.info("Daily email trigger time reached. Sending email...")
            async with AsyncSessionLocal() as session:
                await send_daily_email_digest(session)
                
        except asyncio.CancelledError:
            logger.info("Daily email worker loop cancelled")
            break
        except Exception as e:
            logger.error(f"Error in daily email worker loop: {e}")
            # Protect against continuous spinning on failure
            await asyncio.sleep(60)
