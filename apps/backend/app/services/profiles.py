from typing import Any

from fastapi import HTTPException, status

from app.schemas.profile import ProfileResponse, TrackId
from app.services.auth import AuthenticatedUser


def get_or_create_profile(client: Any, user: AuthenticatedUser) -> ProfileResponse:
    existing = (
        client.table("profiles")
        .select("id, email, full_name, selected_track")
        .eq("id", user.id)
        .maybe_single()
        .execute()
    )
    row = getattr(existing, "data", None)
    if isinstance(row, dict):
        return ProfileResponse.model_validate(row)

    created = (
        client.table("profiles")
        .upsert(
            {
                "id": user.id,
                "email": user.email,
                "full_name": "",
            },
            on_conflict="id",
        )
        .execute()
    )
    created_data = getattr(created, "data", None)
    if isinstance(created_data, list) and created_data:
        return ProfileResponse.model_validate(created_data[0])
    if isinstance(created_data, dict):
        return ProfileResponse.model_validate(created_data)

    return ProfileResponse(id=user.id, email=user.email, full_name="", selected_track=None)


def update_selected_track(
    client: Any,
    user: AuthenticatedUser,
    selected_track: TrackId,
) -> ProfileResponse:
    get_or_create_profile(client, user)
    updated = (
        client.table("profiles")
        .update({"selected_track": selected_track})
        .eq("id", user.id)
        .execute()
    )
    updated_data = getattr(updated, "data", None)
    if isinstance(updated_data, list) and updated_data:
        return ProfileResponse.model_validate(updated_data[0])
    if isinstance(updated_data, dict):
        return ProfileResponse.model_validate(updated_data)

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Failed to persist selected track.",
    )
