import pytest
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.models import DigestItem

@pytest.mark.asyncio
async def test_create_and_read_digest_item(db_session):
    """Test creating and reading a DigestItem in the database."""
    # Given
    item = DigestItem(
        source="Hacker News",
        external_id="12345",
        title="Test Story Title",
        url="https://example.com/test",
        author="test_user",
        score=42,
        published_at=datetime.utcnow()
    )
    
    # When
    db_session.add(item)
    await db_session.commit()
    
    # Then
    query = select(DigestItem).where(DigestItem.external_id == "12345")
    result = await db_session.execute(query)
    db_item = result.scalar_one()
    
    assert db_item.id is not None
    assert db_item.source == "Hacker News"
    assert db_item.title == "Test Story Title"
    assert db_item.url == "https://example.com/test"
    assert db_item.author == "test_user"
    assert db_item.score == 42
    assert isinstance(db_item.published_at, datetime)
    assert isinstance(db_item.created_at, datetime)

@pytest.mark.asyncio
async def test_unique_constraint_source_external_id(db_session):
    """Test that duplicate compound source and external_id keys trigger IntegrityError."""
    # Given
    now = datetime.utcnow()
    item1 = DigestItem(
        source="TechCrunch",
        external_id="guid-tc-1",
        title="Article 1",
        url="https://techcrunch.com/1",
        published_at=now
    )
    item2 = DigestItem(
        source="TechCrunch",
        external_id="guid-tc-1",  # Same external_id & source
        title="Article 1 (Updated)",
        url="https://techcrunch.com/1-updated",
        published_at=now
    )
    
    # When
    db_session.add(item1)
    await db_session.commit()
    
    db_session.add(item2)
    
    # Then
    with pytest.raises(IntegrityError):
        await db_session.commit()
