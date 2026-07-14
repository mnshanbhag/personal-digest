import pytest
from datetime import datetime
from app.models import DigestItem

@pytest.mark.asyncio
async def test_get_dashboard_html(client):
    """Test dashboard index route renders HTML template."""
    # When
    response = await client.get("/")
    
    # Then
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Personal Dev Digest" in response.text
    assert "sync-button" in response.text
    assert "feed-container" in response.text

@pytest.mark.asyncio
async def test_get_digest_api_empty(client):
    """Test retrieving digest items list when DB is empty."""
    # When
    response = await client.get("/api/digest")
    
    # Then
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 0

@pytest.mark.asyncio
async def test_get_digest_api_filtering_and_sorting(client, db_session):
    """Test retrieving digest items with source filter, title search, and sorting."""
    # Given: Seed data
    item_hn = DigestItem(
        source="Hacker News",
        external_id="1",
        title="FastAPI is amazing",
        url="https://example.com/1",
        author="coder",
        score=150,
        published_at=datetime(2026, 7, 14, 12, 0, 0)
    )
    item_tc = DigestItem(
        source="TechCrunch",
        external_id="https://example.com/2",
        title="Venture Capital in AI is surging",
        url="https://example.com/2",
        author="reporter",
        score=0,
        published_at=datetime(2026, 7, 14, 13, 0, 0)
    )
    db_session.add_all([item_hn, item_tc])
    await db_session.commit()
    
    # When: Retrieve all (should be sorted by published_at DESC by default)
    res_all = await client.get("/api/digest")
    assert res_all.status_code == 200
    all_data = res_all.json()
    assert len(all_data) == 2
    assert all_data[0]["title"] == "Venture Capital in AI is surging"  # Newest first
    
    # When: Filter by source
    res_hn = await client.get("/api/digest?source=Hacker News")
    hn_data = res_hn.json()
    assert len(hn_data) == 1
    assert hn_data[0]["source"] == "Hacker News"
    
    # When: Search by title
    res_search = await client.get("/api/digest?search=FastAPI")
    search_data = res_search.json()
    assert len(search_data) == 1
    assert "FastAPI" in search_data[0]["title"]
    
    # When: Sort by score DESC
    res_score = await client.get("/api/digest?sort_by=score")
    score_data = res_score.json()
    assert score_data[0]["score"] == 150
    assert score_data[0]["source"] == "Hacker News"

@pytest.mark.asyncio
async def test_get_stats_api(client, db_session):
    """Test retrieving metrics stats via the stats endpoint."""
    # Given: Seed data
    item_hn = DigestItem(
        source="Hacker News",
        external_id="1",
        title="HN Story",
        url="https://example.com/1",
        score=50,
        published_at=datetime.utcnow()
    )
    db_session.add(item_hn)
    await db_session.commit()
    
    # When
    response = await client.get("/api/digest/stats")
    
    # Then
    assert response.status_code == 200
    data = response.json()
    assert data["total_count"] == 1
    assert data["hn_count"] == 1
    assert data["tc_count"] == 0
    assert data["last_fetched"] is not None

@pytest.mark.asyncio
async def test_post_manual_fetch_api(client, mock_external_requests):
    """Test manually triggering feed sync via POST endpoint."""
    # When
    response = await client.post("/api/digest/fetch")
    
    # Then
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["upserted_count"] == 17  # 15 HN + 2 TechCrunch
