from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict

class DigestItemBase(BaseModel):
    source: str
    external_id: str
    title: str
    url: str
    author: Optional[str] = None
    score: Optional[int] = 0
    published_at: datetime

class DigestItemCreate(DigestItemBase):
    pass

class DigestItemResponse(DigestItemBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class DigestStats(BaseModel):
    total_count: int
    hn_count: int
    tc_count: int
    last_fetched: Optional[datetime] = None
