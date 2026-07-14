from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Index
from app.database import Base

class DigestItem(Base):
    __tablename__ = "digest_items"

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String, nullable=False, index=True)  # 'Hacker News' or 'TechCrunch'
    external_id = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    url = Column(String, nullable=False)
    author = Column(String, nullable=True)
    score = Column(Integer, nullable=True, default=0)  # HN points, null or 0 for TechCrunch
    published_at = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Composite unique index to prevent duplicate entries
    __table_args__ = (
        Index("ix_source_external_id", "source", "external_id", unique=True),
    )

    def __repr__(self):
        return f"<DigestItem(id={self.id}, source='{self.source}', title='{self.title[:30]}...', score={self.score})>"
