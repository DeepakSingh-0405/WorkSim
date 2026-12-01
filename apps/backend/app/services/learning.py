from typing import Any

from fastapi import HTTPException, status

from app.schemas.learning import LearningHubResponse, LearningResourceItem
from app.schemas.profile import TrackId
from app.services.auth import AuthenticatedUser

SKILL_GAP_THRESHOLD = 75.0


def get_learning_hub(
    client: Any,
    user: AuthenticatedUser,
    track: TrackId,
) -> LearningHubResponse:
    res_query = (
        client.table("learning_resources")
        .select(
            "id, track, dimension, topic, title, source_url, difficulty, "
            "estimated_reading_minutes, summary, snippet, takeaways, is_canonical"
        )
        .eq("track", track)
        .order("created_at")
        .execute()
    )
    rows = getattr(res_query, "data", None) or []

    graph_query = (
        client.table("user_skill_graph")
        .select("skill_scores, studied_resource_ids")
        .eq("user_id", user.id)
        .eq("track", track)
        .maybe_single()
        .execute()
    )
    graph_row = getattr(graph_query, "data", None)
    skill_scores = (
        graph_row.get("skill_scores") or {}
        if isinstance(graph_row, dict)
        else {}
    )
    studied_ids = [
        str(rid)
        for rid in (graph_row.get("studied_resource_ids") or [] if isinstance(graph_row, dict) else [])
    ]
    studied_set = set(studied_ids)

    resources: list[LearningResourceItem] = []
    for row in rows:
        dim = str(row.get("dimension", ""))
        dim_score = skill_scores.get(dim)
        is_gap = dim_score is not None and float(dim_score) < SKILL_GAP_THRESHOLD
        raw_takeaways = row.get("takeaways")
        takeaways = [str(t) for t in raw_takeaways] if isinstance(raw_takeaways, list) else []

        resources.append(
            LearningResourceItem(
                id=str(row["id"]),
                track=row["track"],
                dimension=dim,
                topic=str(row.get("topic", "")),
                title=str(row.get("title", "")),
                source_url=str(row.get("source_url", "")),
                difficulty=str(row.get("difficulty", "intermediate")),
                estimated_reading_minutes=int(row.get("estimated_reading_minutes", 10)),
                summary=str(row.get("summary", "")),
                snippet=str(row.get("snippet", "")),
                takeaways=takeaways,
                is_canonical=bool(row.get("is_canonical", False)),
                recommended=is_gap,
                studied=str(row["id"]) in studied_set,
            )
        )

    return LearningHubResponse(
        track=track,
        skill_scores={k: float(v) for k, v in skill_scores.items()},
        studied_resource_ids=studied_ids,
        resources=resources,
    )


def mark_resource_studied(
    client: Any,
    user: AuthenticatedUser,
    track: TrackId,
    resource_id: str,
    studied: bool = True,
) -> LearningHubResponse:
    resource_check = (
        client.table("learning_resources")
        .select("id, track")
        .eq("id", resource_id)
        .eq("track", track)
        .maybe_single()
        .execute()
    )
    if not isinstance(getattr(resource_check, "data", None), dict):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Learning resource not found for this track.",
        )

    graph_query = (
        client.table("user_skill_graph")
        .select("id, skill_scores, studied_resource_ids")
        .eq("user_id", user.id)
        .eq("track", track)
        .maybe_single()
        .execute()
    )
    graph_row = getattr(graph_query, "data", None)
    skill_scores = (
        dict(graph_row.get("skill_scores") or {})
        if isinstance(graph_row, dict)
        else {}
    )
    studied_ids = [
        str(rid)
        for rid in (graph_row.get("studied_resource_ids") or [] if isinstance(graph_row, dict) else [])
    ]

    if studied and resource_id not in studied_ids:
        studied_ids.append(resource_id)
    elif not studied and resource_id in studied_ids:
        studied_ids = [rid for rid in studied_ids if rid != resource_id]

    client.table("user_skill_graph").upsert(
        {
            "user_id": user.id,
            "track": track,
            "skill_scores": skill_scores,
            "studied_resource_ids": studied_ids,
        },
        on_conflict="user_id,track",
    ).execute()

    return get_learning_hub(client, user, track)
