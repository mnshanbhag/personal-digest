import asyncio
import calendar
import logging
import time
from datetime import datetime
import feedparser
import httpx
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from app.database import AsyncSessionLocal
from app.models import DigestItem

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("digest_worker")

HN_TOP_STORIES_URL = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM_URL_TEMPLATE = "https://hacker-news.firebaseio.com/v0/item/{id}.json"
TECHCRUNCH_FEED_URL = "https://techcrunch.com/feed/"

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
        except Exception as e:
            logger.error(f"Unhandled error in hourly background worker: {e}")
        
        # Sleep for an hour
        logger.info("Worker sleeping for 3600 seconds...")
        await asyncio.sleep(3600)
