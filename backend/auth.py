"""
ALOA V3 — Supabase JWT Verification & Request Identity Dependency
Validates bearer access tokens issued by Supabase Auth using public JWKS (ES256/ECDSA)
or the Supabase `/auth/v1/user` verification endpoint.

Never relies on privileged secret keys and never trusts client-supplied user IDs.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(_PROJECT_ROOT, ".env"), override=False)
load_dotenv(os.path.join(_PROJECT_ROOT, "frontend", ".env.local"), override=False)

_BEARER_SCHEME = HTTPBearer(auto_error=False)
_JWKS_LOCK = threading.Lock()
_JWKS_CACHE: Dict[str, Any] = {"url": "", "keys": {}, "fetched_at": 0.0}
_JWKS_TTL_SEC = 300.0


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified user identity extracted strictly from a validated Supabase access token."""

    user_id: str
    email: str = ""
    role: str = "authenticated"
    first_name: str = ""
    last_name: str = ""
    access_token: str = field(default="", repr=False)


def get_supabase_url() -> str:
    """Resolve the configured Supabase project URL from environment variables."""
    return (
        os.environ.get("SUPABASE_URL")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
        or ""
    ).strip().rstrip("/")


def get_supabase_publishable_key() -> str:
    """Resolve the configured public Supabase publishable/anon key from environment variables."""
    return (
        os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY")
        or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
        or ""
    ).strip()


def safe_user_namespace(user_id: str) -> str:
    """Return a filesystem-safe, traversal-proof directory segment for a verified user ID."""
    clean = re.sub(r"[^a-zA-Z0-9_\-]", "", str(user_id or "").strip())
    if not clean:
        raise ValueError("Invalid authenticated user identifier")
    return clean


def _b64url_decode(segment: str) -> bytes:
    padded = segment + "=" * ((4 - len(segment) % 4) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _fetch_jwks(supabase_url: str, force_refresh: bool = False) -> Dict[str, dict]:
    jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"
    now = time.time()

    with _JWKS_LOCK:
        if (
            not force_refresh
            and _JWKS_CACHE["url"] == jwks_url
            and _JWKS_CACHE["keys"]
            and (now - _JWKS_CACHE["fetched_at"]) < _JWKS_TTL_SEC
        ):
            return dict(_JWKS_CACHE["keys"])

    req = urllib.request.Request(
        jwks_url,
        headers={"Accept": "application/json", "User-Agent": "ALOA-V3-Backend/3.0"},
    )
    pub_key = get_supabase_publishable_key()
    if pub_key:
        req.add_header("apikey", pub_key)

    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    key_map: Dict[str, dict] = {}
    for item in data.get("keys") or []:
        if isinstance(item, dict) and item.get("kid"):
            key_map[str(item["kid"])] = item

    with _JWKS_LOCK:
        _JWKS_CACHE["url"] = jwks_url
        _JWKS_CACHE["keys"] = key_map
        _JWKS_CACHE["fetched_at"] = time.time()

    return key_map


def _verify_es256_jwt(token: str, supabase_url: str) -> Dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed JWT structure")

    header_b64, payload_b64, sig_b64 = parts
    header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
    payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))

    alg = header.get("alg")
    kid = header.get("kid")
    if alg != "ES256" or not kid:
        raise ValueError(f"Unsupported JWT header algorithm: {alg}")

    jwk_map = _fetch_jwks(supabase_url)
    jwk = jwk_map.get(str(kid))
    if not jwk:
        jwk_map = _fetch_jwks(supabase_url, force_refresh=True)
        jwk = jwk_map.get(str(kid))
    if not jwk:
        raise ValueError("Unknown JWT signing key id")

    if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise ValueError("Unsupported JWK elliptic curve")

    x_int = int.from_bytes(_b64url_decode(jwk["x"]), "big")
    y_int = int.from_bytes(_b64url_decode(jwk["y"]), "big")
    public_numbers = ec.EllipticCurvePublicNumbers(x_int, y_int, ec.SECP256R1())
    public_key = public_numbers.public_key()

    raw_sig = _b64url_decode(sig_b64)
    if len(raw_sig) != 64:
        raise ValueError("Invalid ES256 signature length")
    r_int = int.from_bytes(raw_sig[:32], "big")
    s_int = int.from_bytes(raw_sig[32:], "big")
    der_sig = encode_dss_signature(r_int, s_int)

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    public_key.verify(der_sig, signing_input, ec.ECDSA(hashes.SHA256()))

    now = time.time()
    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or exp <= now - 5:
        raise ValueError("Access token expired")

    nbf = payload.get("nbf")
    if isinstance(nbf, (int, float)) and nbf > now + 5:
        raise ValueError("Access token not yet active")

    expected_iss = f"{supabase_url}/auth/v1"
    if payload.get("iss") != expected_iss:
        raise ValueError("Token issuer mismatch")

    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise ValueError("Token subject missing")

    return payload


def _verify_via_supabase_userinfo(token: str, supabase_url: str, publishable_key: str) -> Dict[str, Any]:
    if not publishable_key:
        raise ValueError("Supabase publishable key not configured")

    req = urllib.request.Request(
        f"{supabase_url}/auth/v1/user",
        headers={
            "apikey": publishable_key,
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "ALOA-V3-Backend/3.0",
        },
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        if resp.status != 200:
            raise ValueError("Supabase auth rejected access token")
        user_obj = json.loads(resp.read().decode("utf-8"))

    sub = user_obj.get("id")
    if not isinstance(sub, str) or not sub.strip():
        raise ValueError("Invalid Supabase user response")

    return {
        "sub": sub,
        "email": user_obj.get("email", ""),
        "role": user_obj.get("role", "authenticated"),
        "user_metadata": user_obj.get("user_metadata") or {},
    }


def verify_supabase_token(token: str) -> AuthenticatedUser:
    """Validate a Supabase JWT and return the verified `AuthenticatedUser`."""
    clean_token = (token or "").strip()
    if not clean_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    supabase_url = get_supabase_url()
    if not supabase_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase authentication endpoint is not configured on backend.",
        )

    try:
        parts = clean_token.split(".")
        header_alg = None
        if len(parts) == 3:
            header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
            header_alg = header.get("alg")

        if header_alg == "ES256":
            claims = _verify_es256_jwt(clean_token, supabase_url)
        else:
            claims = _verify_via_supabase_userinfo(
                clean_token, supabase_url, get_supabase_publishable_key()
            )
    except HTTPException:
        raise
    except (urllib.error.HTTPError, urllib.error.URLError, Exception):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    meta = claims.get("user_metadata") or {}
    return AuthenticatedUser(
        user_id=str(claims["sub"]),
        email=str(claims.get("email") or ""),
        role=str(claims.get("role") or "authenticated"),
        first_name=str(meta.get("first_name") or meta.get("given_name") or ""),
        last_name=str(meta.get("last_name") or meta.get("family_name") or ""),
        access_token=clean_token,
    )


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_BEARER_SCHEME),
) -> AuthenticatedUser:
    """FastAPI dependency enforcing valid Supabase Bearer authentication."""
    if not credentials or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_supabase_token(credentials.credentials)
