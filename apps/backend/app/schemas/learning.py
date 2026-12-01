from pydantic import BaseModel, ConfigDict, Field

from app.schemas.profile import TrackId


class LearningResourceItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    track: TrackId
    dimension: str
    topic: str
    title: str
    source_url: str
    difficulty: str
    estimated_reading_minutes: int
    summary: str
    snippet: str
    takeaways: list[str] = Field(default_factory=list)
    is_canonical: bool = False
    recommended: bool = False
    studied: bool = False


class LearningHubResponse(BaseModel):
    track: TrackId
    skill_scores: dict[str, float] = Field(default_factory=dict)
    studied_resource_ids: list[str] = Field(default_factory=list)
    resources: list[LearningResourceItem] = Field(default_factory=list)


class MarkStudiedRequest(BaseModel):
    resource_id: str = Field(min_length=1)
    studied: bool = True
