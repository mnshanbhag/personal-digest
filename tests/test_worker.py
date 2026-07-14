import pytest
from datetime import datetime
from sqlalchemy import select
from app.models import DigestItem
from app.worker import (
    fetch_hacker_news_stories,
    fetch_techcrunch_rss,
    upsert_digest_items,
    run_sync_job
)

@pytest.mark.asyncio
async def test_fetch_hn_stories(mock_external_requests):
    """Test fetching Hacker News stories via the scraper."""
    # When
    stories = await fetch_hacker_news_stories(limit=15)
    
    # Then
    assert len(stories) == 15
    first_story = stories[0]
    assert first_story["source"] == "Hacker News"
    assert first_story["external_id"] == "1"
    assert first_story["title"] == "HN Test Story 1"
    assert first_story["url"] == "https://example.com/hn-1"
    assert first_story["author"] == "author_1"
    assert first_story["score"] == 15
    assert isinstance(first_story["published_at"], datetime)

@pytest.mark.asyncio
async def test_fetch_techcrunch_rss(mock_external_requests):
    """Test parsing TechCrunch RSS feed articles."""
    # When
    articles = await fetch_techcrunch_rss()
    
    # Then
    assert len(articles) == 2
    first_art = articles[0]
    assert first_art["source"] == "TechCrunch"
    assert first_art["external_id"] == "https://techcrunch.com/article-1"
    assert first_art["title"] == "TechCrunch Article 1"
    assert first_art["url"] == "https://techcrunch.com/article-1"
    assert first_art["author"] == "TC Writer 1"
    assert first_art["score"] == 0
    assert isinstance(first_art["published_at"], datetime)

@pytest.mark.asyncio
async def test_upsert_digest_items(db_session):
    """Test upsert logic inserts new items and updates existing items (like score)."""
    # Given: Initial item
    now = datetime.utcnow()
    item_initial = {
        "source": "Hacker News",
        "external_id": "999",
        "title": "Initial Title",
        "url": "https://example.com/999",
        "author": "user",
        "score": 10,
        "published_at": now
    }
    
    # When: Initial Insert
    inserted = await upsert_digest_items(db_session, [item_initial])
    assert inserted == 1
    
    # Then verify insertion
    query = select(DigestItem).where(DigestItem.external_id == "999")
    res = await db_session.execute(query)
    db_item = res.scalar_one()
    assert db_item.score == 10
    
    # Given: Updated details for same source/external_id
    item_update = {
        "source": "Hacker News",
        "external_id": "999",
        "title": "Updated Title",
        "url": "https://example.com/999-updated",
        "author": "user",
        "score": 105,  # Score increased!
        "published_at": now
    }
    
    # When: Upsert updated item
    updated = await upsert_digest_items(db_session, [item_update])
    assert updated == 1
    
    # Then verify values are updated in place, no duplicate rows created
    db_session.expire_all()
    res = await db_session.execute(select(DigestItem).where(DigestItem.external_id == "999"))
    db_items = res.scalars().all()
    
    assert len(db_items) == 1
    assert db_items[0].title == "Updated Title"
    assert db_items[0].url == "https://example.com/999-updated"
    assert db_items[0].score == 105
