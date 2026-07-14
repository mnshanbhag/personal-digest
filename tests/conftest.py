import asyncio
import os
import pytest
from unittest.mock import MagicMock, AsyncMock

# Override database URL to use an in-memory SQLite database for testing
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

from app.database import engine, Base, get_db
from app.main import app

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session", autouse=True)
async def init_db():
    """Create tables on database before running any tests."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest.fixture
async def db_session():
    """Yield a database session and clean up tables after each test."""
    async with engine.connect() as conn:
        transaction = await conn.begin()
        # Create a sessionmaker bound to the connection
        from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
        Session = async_sessionmaker(
            bind=conn,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False
        )
        async with Session() as session:
            yield session
            await session.rollback()
        await transaction.rollback()

@pytest.fixture
async def client(db_session):
    """Yield an AsyncClient for testing API endpoints."""
    from httpx import AsyncClient, ASGITransport
    
    # Override get_db dependency to use the test session
    async def override_get_db():
        yield db_session
        
    app.dependency_overrides[get_db] = override_get_db
    
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
        
    app.dependency_overrides.clear()

@pytest.fixture
def mock_hn_stories():
    """Mock stories returned by Hacker News API."""
    return [
        {
            "id": i,
            "type": "story",
            "by": f"author_{i}",
            "time": 1780000000 + i * 10,
            "title": f"HN Test Story {i}",
            "url": f"https://example.com/hn-{i}",
            "score": 10 + i * 5
        } for i in range(1, 16)
    ]

@pytest.fixture
def mock_tc_xml():
    """Mock XML RSS feed content returned by TechCrunch."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel>
    <title>TechCrunch</title>
    <link>https://techcrunch.com</link>
    <description>Technology news and analysis</description>
    <item>
        <title>TechCrunch Article 1</title>
        <link>https://techcrunch.com/article-1</link>
        <guid>https://techcrunch.com/article-1</guid>
        <dc:creator>TC Writer 1</dc:creator>
        <pubDate>Tue, 14 Jul 2026 21:00:00 +0000</pubDate>
    </item>
    <item>
        <title>TechCrunch Article 2</title>
        <link>https://techcrunch.com/article-2</link>
        <guid>https://techcrunch.com/article-2</guid>
        <dc:creator>TC Writer 2</dc:creator>
        <pubDate>Tue, 14 Jul 2026 20:30:00 +0000</pubDate>
    </item>
</channel>
</rss>
"""

@pytest.fixture
def mock_external_requests(monkeypatch, mock_hn_stories, mock_tc_xml):
    """Monkeypatch httpx.AsyncClient.get to mock external API requests."""
    
    class MockResponse:
        def __init__(self, json_data=None, text_data=None, status_code=200):
            self._json = json_data
            self.text = text_data
            self.status_code = status_code
            
        def json(self):
            return self._json
            
    async def mock_get(self, url, *args, **kwargs):
        # Hacker News top stories list
        if "topstories.json" in url:
            ids = [story["id"] for story in mock_hn_stories]
            return MockResponse(json_data=ids)
            
        # Hacker News individual items
        elif "item/" in url:
            item_id = int(url.split("/")[-1].split(".")[0])
            for story in mock_hn_stories:
                if story["id"] == item_id:
                    return MockResponse(json_data=story)
            return MockResponse(status_code=404)
            
        # TechCrunch RSS Feed
        elif "techcrunch.com/feed" in url:
            return MockResponse(text_data=mock_tc_xml)
            
        return MockResponse(status_code=404)
        
    from httpx import AsyncClient
    monkeypatch.setattr(AsyncClient, "get", mock_get)
