from typing import Any

from fastapi import Depends, Header, HTTPException, status
from pydantic import BaseModel

from app.db.supabase import get_supabase_client


class AuthenticatedUser(BaseModel):
    id: str
    email: str = ""


def extract_bearer_token(authorization: str | None = Header(default=None)) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header.",
        )
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization scheme. Expected Bearer token.",
        )
    return token.strip()


def verify_supabase_token(client: Any, token: str) -> AuthenticatedUser:
    try:
        claims_response = client.auth.get_claims(token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc

    claims = getattr(claims_response, "claims", None)
    if isinstance(claims_response, dict):
        claims = claims_response.get("claims", claims_response)

    if not isinstance(claims, dict) or not claims.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )

    return AuthenticatedUser(
        id=str(claims["sub"]),
        email=str(claims.get("email") or ""),
    )


def get_current_user(
    token: str = Depends(extract_bearer_token),
    client: Any = Depends(get_supabase_client),
) -> AuthenticatedUser:
    return verify_supabase_token(client, token)
