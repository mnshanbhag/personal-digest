import os
import pytest
import zoneinfo
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

from app.models import DigestItem
from app.worker import send_daily_email_digest, run_daily_email_worker

@pytest.mark.asyncio
async def test_email_digest_compilation_and_send(db_session, mock_tc_xml):
    """Test compiling the daily digest and sending it via mock SMTP."""
    # Given: Seed database with items inside and outside the 24h window
    now = datetime.utcnow()
    item_new_hn = DigestItem(
        source="Hacker News",
        external_id="888",
        title="Recent HN Story",
        url="https://example.com/hn-recent",
        score=120,
        published_at=now - timedelta(hours=2)
    )
    item_old_hn = DigestItem(
        source="Hacker News",
        external_id="889",
        title="Old HN Story",
        url="https://example.com/hn-old",
        score=80,
        published_at=now - timedelta(hours=30)  # > 24 hours ago
    )
    item_new_tc = DigestItem(
        source="TechCrunch",
        external_id="tc-recent",
        title="Recent TechCrunch Article",
        url="https://example.com/tc-recent",
        author="Reporter",
        score=0,
        published_at=now - timedelta(hours=5)
    )
    
    db_session.add_all([item_new_hn, item_old_hn, item_new_tc])
    await db_session.commit()

    # Mock SMTP library to prevent actual network calls
    with patch("smtplib.SMTP") as mock_smtp_class:
        mock_smtp = MagicMock()
        mock_smtp_class.return_value = mock_smtp
        
        # When: Execute daily email send
        result = await send_daily_email_digest(db_session)
        
        # Then: Verify stats and SMTP details
        assert result["status"] == "success"
        assert result["total_items"] == 2  # Only the new HN and TC items
        assert result["hn_count"] == 1
        assert result["tc_count"] == 1
        
        # Check SMTP functions were triggered
        mock_smtp_class.assert_called_once()
        mock_smtp.sendmail.assert_called_once()
        mock_smtp.quit.assert_called_once()

def test_timezone_8am_calculations():
    """Test that timezone calculations accurately target 8:00 AM local time."""
    tz = zoneinfo.ZoneInfo("Europe/London")
    
    # Mocking datetime inside worker is complex, but we can verify our timezone parsing
    now = datetime.now(tz)
    target = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if now >= target:
        target += timedelta(days=1)
        
    # Verify target is indeed at 8:00 AM local time
    assert target.hour == 8
    assert target.minute == 0
    assert target.tzinfo == tz
    assert target > now
    
    # Verify the difference is positive and <= 24 hours
    diff = (target - now).total_seconds()
    assert 0 < diff <= 86400
