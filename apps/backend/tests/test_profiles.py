from dataclasses import dataclass
from typing import Any

from fastapi.testclient import TestClient

from app.db.supabase import get_supabase_client
from app.main import app


@dataclass
class FakeResponse:
    data: Any


class FakeAuth:
    def __init__(self, tokens: dict[str, dict[str, str]]) -> None:
        self._tokens = tokens

    def get_claims(self, token: str) -> dict[str, Any]:
        if token not in self._tokens:
            raise ValueError("Invalid token")
        return {"claims": self._tokens[token]}


class FakeProfilesQuery:
    def __init__(self, store: dict[str, dict[str, Any]]) -> None:
        self._store = store
        self._op: str | None = None
        self._filter_id: str | None = None
        self._payload: dict[str, Any] | None = None

    def select(self, _columns: str) -> "FakeProfilesQuery":
        self._op = "select"
        return self

    def eq(self, _col: str, value: str) -> "FakeProfilesQuery":
        self._filter_id = value
        return self

    def maybe_single(self) -> "FakeProfilesQuery":
        return self

    def upsert(self, payload: dict[str, Any], on_conflict: str = "id") -> "FakeProfilesQuery":
        self._op = "upsert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any]) -> "FakeProfilesQuery":
        self._op = "update"
        self._payload = payload
        return self

    def execute(self) -> FakeResponse:
        if self._op == "select":
            return FakeResponse(self._store.get(self._filter_id or ""))
        if self._op == "upsert" and self._payload:
            row_id = self._payload["id"]
            existing = self._store.get(row_id)
            if not existing:
                self._store[row_id] = {
                    "id": row_id,
                    "email": self._payload.get("email", ""),
                    "full_name": self._payload.get("full_name", ""),
                    "selected_track": None,
                }
            return FakeResponse([self._store[row_id]])
        if self._op == "update" and self._payload and self._filter_id:
            row = self._store[self._filter_id]
            row.update(self._payload)
            return FakeResponse([row])
        return FakeResponse(None)


class FakeSupabaseClient:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, Any]] = {}
        self.auth = FakeAuth({"valid-token": {"sub": "user-123", "email": "dev@worksim.test"}})

    def table(self, name: str) -> FakeProfilesQuery:
        assert name == "profiles"
        return FakeProfilesQuery(self.store)


def test_profile_requires_bearer_token() -> None:
    fake = FakeSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake
    try:
        client = TestClient(app)
        res = client.get("/api/me")
        assert res.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_profile_rejects_invalid_token() -> None:
    fake = FakeSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake
    try:
        client = TestClient(app)
        res = client.get("/api/me", headers={"Authorization": "Bearer wrong-token"})
        assert res.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_get_and_update_profile_track() -> None:
    fake = FakeSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake
    try:
        client = TestClient(app)
        headers = {"Authorization": "Bearer valid-token"}

        me = client.get("/api/me", headers=headers)
        assert me.status_code == 200
        assert me.json() == {
            "id": "user-123",
            "email": "dev@worksim.test",
            "full_name": "",
            "selected_track": None,
        }

        updated = client.patch("/api/me/track", headers=headers, json={"selected_track": "swe"})
        assert updated.status_code == 200
        assert updated.json()["selected_track"] == "swe"

        invalid = client.patch("/api/me/track", headers=headers, json={"selected_track": "invalid"})
        assert invalid.status_code == 422
    finally:
        app.dependency_overrides.clear()
