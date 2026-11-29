from typing import Literal

from pydantic import BaseModel, ConfigDict

VALID_TRACKS = ("swe", "ml", "pm", "sales", "devops", "fde")
TrackId = Literal["swe", "ml", "pm", "sales", "devops", "fde"]


class ProfileResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    email: str
    full_name: str = ""
    selected_track: TrackId | None = None


class UpdateTrackRequest(BaseModel):
    selected_track: TrackId
