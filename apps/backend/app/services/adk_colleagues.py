import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.models.google_llm import Gemini
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool
from google.genai import types

from app.config import get_settings
from app.schemas.scenario import ScenarioDetail
from app.services.ai_assistant import (
    MAX_FILE_EXCERPT_CHARS,
    MAX_LOG_LINES,
    MAX_RECENT_MESSAGES,
    complete_with_fallback,
)
from app.services.colleagues import ColleaguePersona, MentionRouteResult, route_mention

ADK_APP_NAME = "worksim_colleagues"
ADK_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
)
MAX_TOOL_EXCERPT_CHARS = 2500


@dataclass
class ColleagueReply:
    text: str
    model: str
    degraded: bool
    route: MentionRouteResult


def normalize_adk_model_name(configured_model: str) -> str:
    cleaned = (configured_model or "").strip()
    if cleaned.startswith("gemini/"):
        return cleaned.removeprefix("gemini/")
    return cleaned or "gemini-2.5-flash"


def build_readonly_tools(
    scenario: ScenarioDetail,
    current_state: dict[str, Any],
) -> list[FunctionTool]:
    """Create strict read-only tools scoped to a single session turn.

    Colleague agents can inspect the scenario brief, workspace file excerpts, and
    initial logs, but have zero write, submission, sandbox, or scoring capabilities.
    """
    task = scenario.initial_codebase.get("task", {})
    files = current_state.get("files") if isinstance(current_state.get("files"), dict) else {}
    logs = scenario.initial_logs[:MAX_LOG_LINES]

    def read_scenario_brief() -> dict[str, Any]:
        """Read the current simulation scenario title, track, objective, and acceptance criteria."""
        criteria = task.get("acceptance_criteria") or []
        return {
            "track": scenario.track,
            "title": scenario.title,
            "difficulty": scenario.difficulty,
            "objective": str(task.get("objective") or scenario.summary)[:800],
            "acceptance_criteria": [str(item)[:300] for item in criteria[:6]],
        }

    def read_workspace_artifact(file_path: str = "") -> dict[str, Any]:
        """Read a bounded excerpt of a candidate workspace file by relative path."""
        available = [str(k) for k in files.keys()][:20]
        target = (file_path or "").strip() or str(current_state.get("active_file") or "")
        if not target or target not in files:
            target = available[0] if available else ""
        content = files.get(target, "") if target else ""
        if not isinstance(content, str):
            content = str(content)
        return {
            "requested_path": file_path,
            "resolved_path": target or None,
            "available_files": available,
            "excerpt": content[:MAX_TOOL_EXCERPT_CHARS],
            "truncated": len(content) > MAX_TOOL_EXCERPT_CHARS,
        }

    def read_recent_logs() -> dict[str, Any]:
        """Read the top recent incident or telemetry log entries for the active scenario."""
        return {
            "logs": [
                {
                    "level": str(entry.get("level", "INFO")),
                    "service": str(entry.get("service", "svc")),
                    "message": str(entry.get("message", ""))[:300],
                }
                for entry in logs
            ]
        }

    return [
        FunctionTool(read_scenario_brief),
        FunctionTool(read_workspace_artifact),
        FunctionTool(read_recent_logs),
    ]


def build_colleague_agent(
    persona: ColleaguePersona,
    scenario: ScenarioDetail,
    current_state: dict[str, Any],
    *,
    model_id: str,
    api_key: str,
) -> LlmAgent:
    """Construct a Google ADK LlmAgent configured with a read-only colleague toolset."""
    tools = build_readonly_tools(scenario, current_state)
    llm = Gemini(
        model=model_id,
        client_kwargs={
            "api_key": api_key,
            "http_options": types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        },
        retry_options=types.HttpRetryOptions(attempts=1),
    )
    return LlmAgent(
        name=persona.handle,
        description=f"{persona.role}: {persona.specialty}",
        model=llm,
        instruction=persona.system_instruction,
        tools=tools,
        disallow_transfer_to_parent=True,
        disallow_transfer_to_peers=True,
        generate_content_config=types.GenerateContentConfig(
            temperature=0.3,
            max_output_tokens=500,
        ),
    )


def build_colleague_prompt(
    route: MentionRouteResult,
    scenario: ScenarioDetail,
    current_state: dict[str, Any],
    question: str,
) -> str:
    task = scenario.initial_codebase.get("task", {})
    objective = str(task.get("objective") or scenario.summary)
    criteria = "\n".join(f"- {item}" for item in (task.get("acceptance_criteria") or [])[:5])

    logs_text = "\n".join(
        f"[{log.get('level', 'INFO')}] {log.get('service', 'svc')}: {log.get('message', '')}"
        for log in scenario.initial_logs[:MAX_LOG_LINES]
    )

    files = current_state.get("files") if isinstance(current_state.get("files"), dict) else {}
    active_file = current_state.get("active_file")
    if not active_file or active_file not in files:
        active_file = next(iter(files.keys()), None)
    file_excerpt = ""
    if active_file and isinstance(files.get(active_file), str):
        file_excerpt = files[active_file][:MAX_FILE_EXCERPT_CHARS]

    messages = current_state.get("messages") if isinstance(current_state.get("messages"), list) else []
    recent_chat = "\n".join(
        f"{m.get('sender', 'User')}: {str(m.get('text', ''))[:300]}"
        for m in messages[-MAX_RECENT_MESSAGES:]
    )

    routing_note = ""
    if route.unresolved_mentions:
        unknown = ", ".join(f"@{m}" for m in route.unresolved_mentions)
        valid = ", ".join(f"@{h}" for h in route.valid_handles)
        routing_note = (
            f"Note: Unknown handle(s) ({unknown}) were mentioned; you are answering as "
            f"@{route.colleague.handle} ({route.colleague.display_name}). Valid handles: {valid}.\n\n"
        )

    return (
        f"{routing_note}"
        "The scenario brief, top logs, active file excerpt, and recent chat are already provided below. "
        "Respond directly and concisely in 2-4 sentences; only call a read-only tool if you need a different workspace file.\n\n"
        f"Track: {scenario.track}\n"
        f"Scenario: {scenario.title} ({scenario.difficulty})\n"
        f"Objective: {objective}\n"
        f"Acceptance criteria:\n{criteria}\n\n"
        f"Recent logs:\n{logs_text or '(none)'}\n\n"
        f"Active file ({active_file or 'none'}):\n{file_excerpt or '(empty)'}\n\n"
        f"Recent channel messages:\n{recent_chat or '(none)'}\n\n"
        f"Candidate message: {question}"
    )


def _extract_event_text(event: Any) -> str:
    content = getattr(event, "content", None)
    if not content:
        return ""
    parts = getattr(content, "parts", None) or []
    chunks: list[str] = []
    for part in parts:
        if getattr(part, "thought", False):
            continue
        text = getattr(part, "text", None)
        if text:
            chunks.append(str(text))
    return "".join(chunks)


def _candidate_adk_models(configured_model: str) -> list[str]:
    primary = normalize_adk_model_name(configured_model)
    candidates = [primary]
    for fallback in ADK_FALLBACK_MODELS:
        if fallback not in candidates:
            candidates.append(fallback)
    return candidates


async def run_adk_stream_turn(
    route: MentionRouteResult,
    scenario: ScenarioDetail,
    current_state: dict[str, Any],
    question: str,
    *,
    model_id: str,
    api_key: str,
    session_id: str,
    user_id: str,
    timeout_seconds: float,
) -> AsyncIterator[str]:
    """Run one ADK colleague turn with SSE streaming and yield non-duplicate text deltas."""
    agent = build_colleague_agent(
        route.colleague,
        scenario,
        current_state,
        model_id=model_id,
        api_key=api_key,
    )
    session_service = InMemorySessionService()
    runner = Runner(
        app_name=ADK_APP_NAME,
        agent=agent,
        session_service=session_service,
        auto_create_session=True,
    )
    run_config = RunConfig(
        streaming_mode=StreamingMode.SSE,
        max_llm_calls=8,
    )
    prompt = build_colleague_prompt(route, scenario, current_state, question)
    content = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])

    adk_session_id = f"{session_id}-{route.colleague.handle}-{uuid4().hex[:8]}"
    emitted_partial = False
    emitted_any = False

    async with asyncio.timeout(timeout_seconds):
        async for event in runner.run_async(
            user_id=user_id,
            session_id=adk_session_id,
            new_message=content,
            run_config=run_config,
        ):
            author = getattr(event, "author", "")
            if author == "user":
                continue
            error_message = getattr(event, "error_message", None) or getattr(event, "errorMessage", None)
            if error_message and not emitted_any:
                raise RuntimeError(str(error_message))

            text = _extract_event_text(event)
            if not text:
                continue

            is_partial = bool(getattr(event, "partial", False))
            if is_partial:
                emitted_partial = True
                emitted_any = True
                yield text
            elif not emitted_partial:
                emitted_any = True
                yield text


async def stream_colleague_reply(
    scenario: ScenarioDetail,
    current_state: dict[str, Any],
    question: str,
    *,
    session_id: str = "session",
    user_id: str = "candidate",
    adk_turn_fn: Callable[..., AsyncIterator[str]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Yield routing metadata, streamed text deltas, and final completion payload."""
    settings = get_settings()
    route = route_mention(scenario.track, question)
    primary_model = normalize_adk_model_name(settings.litellm_gemini_model)

    yield {
        "type": "meta",
        "route": route,
        "model": primary_model,
    }

    unresolved_prefix = ""
    if route.routing_mode == "unresolved":
        unknown = ", ".join(f"@{h}" for h in route.unresolved_mentions)
        valid = ", ".join(f"@{h}" for h in route.valid_handles)
        unresolved_prefix = (
            f"Note: {unknown} is not a recognized handle in this channel (available: {valid}). "
            f"Routing to @{route.colleague.handle}.\n\n"
        )

    if not settings.ai_configured:
        text = unresolved_prefix + (
            f"{route.colleague.display_name} is currently offline (GEMINI_API_KEY is not set on the backend). "
            "You can continue inspecting artifacts, running checks, and submitting your work normally."
        )
        yield {"type": "delta", "text": text}
        yield {
            "type": "complete",
            "text": text,
            "model": primary_model,
            "degraded": True,
            "route": route,
        }
        return

    turn_runner = adk_turn_fn or run_adk_stream_turn
    candidates = _candidate_adk_models(settings.litellm_gemini_model)
    accumulated: list[str] = []
    used_model = primary_model

    if unresolved_prefix:
        accumulated.append(unresolved_prefix)
        yield {"type": "delta", "text": unresolved_prefix}

    for model_id in candidates:
        chunk_buffer: list[str] = []
        try:
            async for chunk in turn_runner(
                route,
                scenario,
                current_state,
                question,
                model_id=model_id,
                api_key=settings.gemini_api_key.strip(),
                session_id=session_id,
                user_id=user_id,
                timeout_seconds=settings.ai_timeout_seconds,
            ):
                if chunk:
                    chunk_buffer.append(chunk)
                    yield {"type": "delta", "text": chunk}
            if chunk_buffer:
                accumulated.extend(chunk_buffer)
                used_model = model_id
                break
        except Exception:
            # If any chunks were already streamed from this model before failure, stop cleanly rather than mixing outputs.
            if chunk_buffer:
                accumulated.extend(chunk_buffer)
                used_model = model_id
                break
            continue

    if len(accumulated) <= (1 if unresolved_prefix else 0):
        # Fallback to LiteLLM if ADK runner failed before producing any chunks.
        try:
            prompt = build_colleague_prompt(route, scenario, current_state, question)
            content, litellm_model = await complete_with_fallback(
                [
                    {"role": "system", "content": route.colleague.system_instruction},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=450,
                temperature=0.3,
            )
            if content:
                accumulated.append(content)
                used_model = litellm_model
                yield {"type": "delta", "text": content}
                yield {
                    "type": "complete",
                    "text": "".join(accumulated),
                    "model": used_model,
                    "degraded": False,
                    "route": route,
                }
                return
        except Exception:
            pass

        degraded_text = (
            f"{route.colleague.display_name} could not respond right now due to a model provider timeout or error. "
            "Your simulation state is unaffected—continue working or try again shortly."
        )
        accumulated.append(degraded_text)
        yield {"type": "delta", "text": degraded_text}
        yield {
            "type": "complete",
            "text": "".join(accumulated),
            "model": used_model,
            "degraded": True,
            "route": route,
        }
        return

    yield {
        "type": "complete",
        "text": "".join(accumulated),
        "model": used_model,
        "degraded": False,
        "route": route,
    }


async def generate_colleague_reply(
    scenario: ScenarioDetail,
    current_state: dict[str, Any],
    question: str,
    *,
    session_id: str = "session",
    user_id: str = "candidate",
    adk_turn_fn: Callable[..., AsyncIterator[str]] | None = None,
) -> ColleagueReply:
    """Non-streaming helper wrapping stream_colleague_reply for /assistant callers."""
    route = route_mention(scenario.track, question)
    text = ""
    model = normalize_adk_model_name(get_settings().litellm_gemini_model)
    degraded = True

    async for item in stream_colleague_reply(
        scenario,
        current_state,
        question,
        session_id=session_id,
        user_id=user_id,
        adk_turn_fn=adk_turn_fn,
    ):
        if item["type"] == "complete":
            text = str(item["text"])
            model = str(item["model"])
            degraded = bool(item["degraded"])
            route = item["route"]

    return ColleagueReply(text=text, model=model, degraded=degraded, route=route)
