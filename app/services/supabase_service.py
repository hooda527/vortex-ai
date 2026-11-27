import os
import time
from typing import Optional
import httpx
from dotenv import load_dotenv
from fastapi import HTTPException, Request, Response, status

ACCESS_COOKIE = "vortex_access_token"
REFRESH_COOKIE = "vortex_refresh_token"


def get_supabase_config() -> tuple[str, str]:
    """Load Supabase URL and anon key dynamically from .env."""
    load_dotenv(override=True)
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    anon_key = os.getenv("SUPABASE_ANON_KEY", "").strip()
    return url, anon_key


def is_supabase_configured() -> bool:
    url, anon_key = get_supabase_config()
    return bool(url and anon_key)


def _headers(access_token: Optional[str] = None) -> dict:
    _, anon_key = get_supabase_config()
    headers = {
        "apikey": anon_key,
        "Content-Type": "application/json",
    }
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    return headers


def _extract_error(resp: httpx.Response, fallback: str) -> str:
    try:
        data = resp.json()
        return data.get("msg") or data.get("error_description") or data.get("message") or data.get("error") or fallback
    except Exception:
        return fallback


def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    is_https = bool(os.getenv("RENDER"))
    response.set_cookie(
        key=ACCESS_COOKIE,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        max_age=3600,
        path="/",
    )
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=refresh_token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        max_age=60 * 60 * 24 * 14,
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")


def supabase_signup(email: str, password: str, full_name: str) -> dict:
    url, _ = get_supabase_config()
    if not url:
        raise HTTPException(status_code=500, detail="Supabase is not configured.")

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            f"{url}/auth/v1/signup",
            headers=_headers(),
            json={
                "email": email,
                "password": password,
                "data": {"full_name": full_name.strip()},
            },
        )
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=_extract_error(resp, "Signup failed."))
    return resp.json()


def supabase_login(email: str, password: str) -> dict:
    url, _ = get_supabase_config()
    if not url:
        raise HTTPException(status_code=500, detail="Supabase is not configured.")

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            f"{url}/auth/v1/token?grant_type=password",
            headers=_headers(),
            json={"email": email, "password": password},
        )
    if resp.status_code >= 400:
        raise HTTPException(status_code=401, detail=_extract_error(resp, "Invalid email or password."))
    return resp.json()


def supabase_refresh(refresh_token: str) -> Optional[dict]:
    url, _ = get_supabase_config()
    if not url or not refresh_token:
        return None
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{url}/auth/v1/token?grant_type=refresh_token",
                headers=_headers(),
                json={"refresh_token": refresh_token},
            )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        return None
    return None


def supabase_logout(access_token: str) -> None:
    url, _ = get_supabase_config()
    if not url or not access_token:
        return
    try:
        with httpx.Client(timeout=10.0) as client:
            client.post(f"{url}/auth/v1/logout", headers=_headers(access_token))
    except Exception:
        pass


def fetch_user_and_profile(access_token: str) -> Optional[dict]:
    """Fetch authenticated user and their RLS-protected profile row."""
    url, _ = get_supabase_config()
    if not url or not access_token:
        return None

    with httpx.Client(timeout=10.0) as client:
        user_resp = client.get(f"{url}/auth/v1/user", headers=_headers(access_token))
        if user_resp.status_code != 200:
            return None
        user = user_resp.json()

        # Query public.profiles using the user's own JWT (enforces RLS)
        prof_resp = client.get(
            f"{url}/rest/v1/profiles",
            headers=_headers(access_token),
            params={"id": f"eq.{user['id']}", "select": "id,full_name,avatar_url,created_at,updated_at"},
        )
        profile = None
        if prof_resp.status_code == 200:
            rows = prof_resp.json()
            profile = rows[0] if rows else None

    return {"user": user, "profile": profile, "access_token": access_token}


def get_current_user(request: Request, response: Response) -> dict:
    """FastAPI dependency to protect authenticated routes."""
    if not is_supabase_configured():
        raise HTTPException(status_code=500, detail="Supabase is not configured.")

    auth_header = request.headers.get("Authorization", "")
    token = auth_header[7:].strip() if auth_header.startswith("Bearer ") else request.cookies.get(ACCESS_COOKIE, "")

    if token:
        session_data = fetch_user_and_profile(token)
        if session_data:
            return session_data

    # Try refresh token cookie if access token was missing or expired
    refresh_token = request.cookies.get(REFRESH_COOKIE, "")
    if refresh_token:
        refreshed = supabase_refresh(refresh_token)
        if refreshed and refreshed.get("access_token"):
            new_access = refreshed["access_token"]
            new_refresh = refreshed.get("refresh_token", refresh_token)
            set_auth_cookies(response, new_access, new_refresh)
            session_data = fetch_user_and_profile(new_access)
            if session_data:
                return session_data

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Please sign in.",
    )


def upload_user_avatar(
    access_token: str,
    user_id: str,
    file_bytes: bytes,
    content_type: str,
    ext: str,
    full_name: str = "",
) -> str:
    """Upload profile picture to Supabase Storage ('avatars' bucket) and save URL in profiles."""
    url, anon_key = get_supabase_config()
    if not url or not anon_key:
        raise HTTPException(status_code=500, detail="Supabase is not configured.")

    object_path = f"{user_id}/avatar.{ext}"
    storage_headers = {
        "apikey": anon_key,
        "Authorization": f"Bearer {access_token}",
        "Content-Type": content_type,
        "x-upsert": "true",
    }

    with httpx.Client(timeout=20.0) as client:
        up_resp = client.post(
            f"{url}/storage/v1/object/avatars/{object_path}",
            headers=storage_headers,
            content=file_bytes,
        )
        if up_resp.status_code >= 400:
            detail = _extract_error(up_resp, "Failed to upload image to Supabase Storage.")
            raise HTTPException(status_code=up_resp.status_code, detail=detail)

        public_url = f"{url}/storage/v1/object/public/avatars/{object_path}?v={int(time.time())}"

        prof_headers = _headers(access_token)
        prof_headers["Prefer"] = "return=representation"
        patch_resp = client.patch(
            f"{url}/rest/v1/profiles",
            headers=prof_headers,
            params={"id": f"eq.{user_id}"},
            json={"avatar_url": public_url},
        )
        if patch_resp.status_code >= 400:
            raise HTTPException(
                status_code=patch_resp.status_code,
                detail=_extract_error(patch_resp, "Uploaded image, but failed to update profile."),
            )
        rows = patch_resp.json() if patch_resp.text else []
        if not rows:
            upsert_headers = _headers(access_token)
            upsert_headers["Prefer"] = "return=representation, resolution=merge-duplicates"
            client.post(
                f"{url}/rest/v1/profiles",
                headers=upsert_headers,
                json={"id": user_id, "full_name": full_name or "Vortex User", "avatar_url": public_url},
            )

    return public_url


def delete_user_avatar(access_token: str, user_id: str) -> None:
    """Clear avatar_url in public.profiles."""
    url, _ = get_supabase_config()
    if not url:
        raise HTTPException(status_code=500, detail="Supabase is not configured.")

    with httpx.Client(timeout=10.0) as client:
        resp = client.patch(
            f"{url}/rest/v1/profiles",
            headers=_headers(access_token),
            params={"id": f"eq.{user_id}"},
            json={"avatar_url": None},
        )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=resp.status_code,
                detail=_extract_error(resp, "Failed to remove profile picture."),
            )
