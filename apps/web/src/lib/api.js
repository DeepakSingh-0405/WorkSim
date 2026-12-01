export class ApiError extends Error {
  constructor(message, { status = 0, code = "NETWORK_ERROR" } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function getApiBaseUrl() {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL?.trim();
  if (!baseUrl) {
    throw new ApiError(
      "Backend API URL is not configured (set NEXT_PUBLIC_API_URL).",
      { status: 0, code: "CONFIG_ERROR" },
    );
  }
  return baseUrl.replace(/\/+$/, "");
}

export async function apiFetch(
  path,
  { method = "GET", body, headers = {}, accessToken, signal, timeoutMs = 15000 } = {},
) {
  const baseUrl = getApiBaseUrl();
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) {
      clearTimeout(timer);
      throw new DOMException("Aborted", "AbortError");
    }
    signal.addEventListener("abort", onExternalAbort, { once: true });
  }

  try {
    const requestHeaders = { ...headers };
    if (accessToken && !requestHeaders.Authorization) {
      requestHeaders.Authorization = `Bearer ${accessToken}`;
    }
    if (body !== undefined && !requestHeaders["Content-Type"]) {
      requestHeaders["Content-Type"] = "application/json";
    }

    const response = await fetch(`${baseUrl}${normalizedPath}`, {
      method,
      headers: requestHeaders,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    const contentType = response.headers.get("content-type") || "";
    const isJson = contentType.includes("application/json");
    const payload = isJson ? await response.json().catch(() => null) : null;

    if (!response.ok) {
      const detail =
        payload && typeof payload.detail === "string"
          ? payload.detail
          : `Backend responded with status ${response.status}.`;
      throw new ApiError(detail, {
        status: response.status,
        code: "HTTP_ERROR",
      });
    }

    if (payload === null || typeof payload !== "object") {
      throw new ApiError("Received unexpected response format from backend.", {
        status: response.status,
        code: "INVALID_RESPONSE",
      });
    }

    return payload;
  } catch (err) {
    if (err instanceof ApiError || err?.name === "AbortError") {
      if (err?.name === "AbortError" && !signal?.aborted) {
        throw new ApiError("Backend request timed out. Please verify the API server is running.", {
          status: 0,
          code: "TIMEOUT",
        });
      }
      throw err;
    }
    throw new ApiError(
      "Cannot reach the backend service. Ensure FastAPI is running and CORS/NEXT_PUBLIC_API_URL are configured.",
      { status: 0, code: "NETWORK_ERROR" },
    );
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onExternalAbort);
  }
}

export function checkBackendHealth({ signal } = {}) {
  return apiFetch("/health", { signal });
}

export function getMyProfile(accessToken, { signal } = {}) {
  return apiFetch("/api/me", { accessToken, signal });
}

export function updateMyTrack(accessToken, selectedTrack, { signal } = {}) {
  return apiFetch("/api/me/track", {
    method: "PATCH",
    accessToken,
    body: { selected_track: selectedTrack },
    signal,
  });
}

export function listScenarios(accessToken, track, { signal } = {}) {
  const query = track ? `?track=${encodeURIComponent(track)}` : "";
  return apiFetch(`/api/scenarios${query}`, { accessToken, signal });
}

export function startOrResumeSession(accessToken, scenarioId, { signal } = {}) {
  return apiFetch("/api/sessions", {
    method: "POST",
    accessToken,
    body: { scenario_id: scenarioId },
    signal,
  });
}

export function getSessionDetail(accessToken, sessionId, { signal } = {}) {
  return apiFetch(`/api/sessions/${encodeURIComponent(sessionId)}`, {
    accessToken,
    signal,
  });
}

export function saveSessionDraft(accessToken, sessionId, { files, activeFile }, { signal } = {}) {
  return apiFetch(`/api/sessions/${encodeURIComponent(sessionId)}/draft`, {
    method: "PUT",
    accessToken,
    body: { files, active_file: activeFile ?? null },
    signal,
  });
}

export function recordSessionEvent(accessToken, sessionId, { type, payload }, { signal } = {}) {
  return apiFetch(`/api/sessions/${encodeURIComponent(sessionId)}/events`, {
    method: "POST",
    accessToken,
    body: { type, payload },
    signal,
  });
}

export function submitSessionWork(accessToken, sessionId, files, { signal } = {}) {
  return apiFetch(`/api/sessions/${encodeURIComponent(sessionId)}/submit`, {
    method: "POST",
    accessToken,
    body: { files },
    signal,
  });
}

export function listMySessions(accessToken, { signal } = {}) {
  return apiFetch("/api/sessions", { accessToken, signal });
}

export function askSessionAssistant(accessToken, sessionId, message, { signal } = {}) {
  return apiFetch(`/api/sessions/${encodeURIComponent(sessionId)}/assistant`, {
    method: "POST",
    accessToken,
    body: { message },
    signal,
    timeoutMs: 30000,
  });
}

export function evaluateSessionWork(accessToken, sessionId, { signal } = {}) {
  return apiFetch(`/api/sessions/${encodeURIComponent(sessionId)}/evaluate`, {
    method: "POST",
    accessToken,
    signal,
    timeoutMs: 60000,
  });
}

export function getSessionScorecard(accessToken, sessionId, { signal } = {}) {
  return apiFetch(`/api/sessions/${encodeURIComponent(sessionId)}/scorecard`, {
    accessToken,
    signal,
  });
}

export function getLearningHub(accessToken, trackId, { signal } = {}) {
  return apiFetch(`/api/learn/${encodeURIComponent(trackId)}`, {
    accessToken,
    signal,
  });
}

export function markLearningResourceStudied(accessToken, trackId, resourceId, studied, { signal } = {}) {
  return apiFetch(`/api/learn/${encodeURIComponent(trackId)}/studied`, {
    method: "POST",
    accessToken,
    body: { resource_id: resourceId, studied },
    signal,
  });
}
