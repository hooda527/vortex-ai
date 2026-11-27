"""
Conversation and message persistence using existing Supabase tables via REST API.
All queries use the authenticated user's JWT so RLS is enforced automatically.
"""
import httpx
from datetime import datetime, timezone
from typing import Optional
from app.services.supabase_service import get_supabase_config, _headers


CONVERSATIONS_URL = lambda base: f"{base}/rest/v1/conversations"
MESSAGES_URL = lambda base: f"{base}/rest/v1/messages"
BOOKMARKS_URL = lambda base: f"{base}/rest/v1/bookmarks"


# ── Helpers ──────────────────────────────────────────────────────────────────

def _rest_headers(access_token: str, prefer: str = "") -> dict:
    h = _headers(access_token)
    if prefer:
        h["Prefer"] = prefer
    return h


def _supabase_error(resp: httpx.Response, fallback: str) -> str:
    try:
        d = resp.json()
        return d.get("message") or d.get("error") or d.get("hint") or fallback
    except Exception:
        return fallback


# ── Conversations ─────────────────────────────────────────────────────────────

def list_conversations(access_token: str, user_id: str) -> list[dict]:
    """Return conversations for the authenticated user, most-recently-updated first."""
    url, _ = get_supabase_config()
    with httpx.Client(timeout=10.0) as client:
        resp = client.get(
            CONVERSATIONS_URL(url),
            headers=_rest_headers(access_token),
            params={
                "user_id": f"eq.{user_id}",
                "select": "id,title,topic,created_at,updated_at",
                "order": "updated_at.desc",
                "limit": "50",
            },
        )
    if resp.status_code == 200:
        return resp.json()
    return []


def create_conversation(access_token: str, user_id: str, title: str, topic: str) -> Optional[dict]:
    """Create a new conversation row and return it."""
    url, _ = get_supabase_config()
    with httpx.Client(timeout=10.0) as client:
        resp = client.post(
            CONVERSATIONS_URL(url),
            headers=_rest_headers(access_token, "return=representation"),
            json={"user_id": user_id, "title": title[:120], "topic": topic},
        )
    if resp.status_code in (200, 201):
        rows = resp.json()
        return rows[0] if rows else None
    print(f"[db_service] create_conversation failed ({resp.status_code}): {resp.text}")
    return None


def update_conversation_title(access_token: str, conversation_id: str, title: str) -> bool:
    """Patch the conversation title (called after first user message)."""
    url, _ = get_supabase_config()
    with httpx.Client(timeout=10.0) as client:
        resp = client.patch(
            CONVERSATIONS_URL(url),
            headers=_rest_headers(access_token),
            params={"id": f"eq.{conversation_id}"},
            json={"title": title[:120]},
        )
    return resp.status_code in (200, 204)


def touch_conversation(access_token: str, conversation_id: str) -> None:
    """Update updated_at on the conversation to push it to top of list."""
    url, _ = get_supabase_config()
    try:
        with httpx.Client(timeout=8.0) as client:
            client.patch(
                CONVERSATIONS_URL(url),
                headers=_rest_headers(access_token),
                params={"id": f"eq.{conversation_id}"},
                json={"updated_at": datetime.now(timezone.utc).isoformat()},
            )
    except Exception:
        pass


def delete_conversation(access_token: str, conversation_id: str) -> bool:
    """Delete a conversation; messages are removed via CASCADE."""
    url, _ = get_supabase_config()
    with httpx.Client(timeout=10.0) as client:
        resp = client.delete(
            CONVERSATIONS_URL(url),
            headers=_rest_headers(access_token),
            params={"id": f"eq.{conversation_id}"},
        )
    return resp.status_code in (200, 204)


# ── Messages ──────────────────────────────────────────────────────────────────

def list_messages(access_token: str, conversation_id: str) -> list[dict]:
    """Return all messages for a conversation in chronological order."""
    url, _ = get_supabase_config()
    with httpx.Client(timeout=10.0) as client:
        resp = client.get(
            MESSAGES_URL(url),
            headers=_rest_headers(access_token),
            params={
                "conversation_id": f"eq.{conversation_id}",
                "select": "id,role,content,error_type,reaction,created_at",
                "order": "created_at.asc",
            },
        )
    if resp.status_code == 200:
        return resp.json()
    return []


def save_message(
    access_token: str,
    conversation_id: str,
    user_id: str,
    role: str,
    content: str,
    error_type: Optional[str] = None,
) -> Optional[dict]:
    """Persist a single message and return the saved row."""
    url, _ = get_supabase_config()
    payload: dict = {
        "conversation_id": conversation_id,
        "user_id": user_id,
        "role": role,
        "content": content,
    }
    if error_type:
        payload["error_type"] = error_type
    with httpx.Client(timeout=10.0) as client:
        resp = client.post(
            MESSAGES_URL(url),
            headers=_rest_headers(access_token, "return=representation"),
            json=payload,
        )
    if resp.status_code in (200, 201):
        rows = resp.json()
        return rows[0] if rows else None
    print(f"[db_service] save_message failed ({resp.status_code}): {resp.text}")
    return None


def update_reaction(access_token: str, message_id: str, reaction: Optional[str]) -> bool:
    """Set or clear a like/dislike reaction on a message."""
    url, _ = get_supabase_config()
    with httpx.Client(timeout=8.0) as client:
        resp = client.patch(
            MESSAGES_URL(url),
            headers=_rest_headers(access_token),
            params={"id": f"eq.{message_id}"},
            json={"reaction": reaction},
        )
    return resp.status_code in (200, 204)


def update_message_content(
    access_token: str,
    message_id: str,
    content: str,
    error_type: Optional[str] = None,
) -> bool:
    """Update an assistant message's content after regeneration."""
    url, _ = get_supabase_config()
    with httpx.Client(timeout=10.0) as client:
        resp = client.patch(
            MESSAGES_URL(url),
            headers=_rest_headers(access_token),
            params={"id": f"eq.{message_id}"},
            json={"content": content, "error_type": error_type, "reaction": None},
        )
    return resp.status_code in (200, 204)


# ── Bookmarks (Phase 5) ───────────────────────────────────────────────────────

def list_bookmarks(access_token: str, user_id: str) -> list[dict]:
    """Return user's bookmarked messages with their conversation metadata."""
    url, _ = get_supabase_config()
    with httpx.Client(timeout=10.0) as client:
        resp = client.get(
            BOOKMARKS_URL(url),
            headers=_rest_headers(access_token),
            params={
                "user_id": f"eq.{user_id}",
                "select": "id,message_id,note,created_at,messages(id,content,conversation_id,created_at,conversations(id,title,topic))",
                "order": "created_at.desc",
                "limit": "50",
            },
        )
    if resp.status_code == 200:
        return resp.json()
    print(f"[db_service] list_bookmarks failed ({resp.status_code}): {resp.text}")
    return []


def add_bookmark(access_token: str, user_id: str, message_id: str) -> Optional[dict]:
    """Save a bookmark for a message (idempotent on user_id + message_id)."""
    url, _ = get_supabase_config()
    headers = _rest_headers(access_token, "return=representation, resolution=merge-duplicates")
    with httpx.Client(timeout=10.0) as client:
        resp = client.post(
            BOOKMARKS_URL(url),
            headers=headers,
            params={"on_conflict": "user_id,message_id"},
            json={"user_id": user_id, "message_id": message_id},
        )
    if resp.status_code in (200, 201):
        rows = resp.json()
        return rows[0] if rows else {"message_id": message_id}
    print(f"[db_service] add_bookmark failed ({resp.status_code}): {resp.text}")
    return None


def remove_bookmark(access_token: str, message_id: str) -> bool:
    """Remove a bookmark by message_id for the authenticated user."""
    url, _ = get_supabase_config()
    with httpx.Client(timeout=10.0) as client:
        resp = client.delete(
            BOOKMARKS_URL(url),
            headers=_rest_headers(access_token),
            params={"message_id": f"eq.{message_id}"},
        )
    return resp.status_code in (200, 204)
