"""
Conversations + Messages REST routes — Phase 3.
All endpoints are protected by get_current_user (Phase 2).
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.services.supabase_service import get_current_user
from app.services.db_service import (
    add_bookmark,
    create_conversation,
    delete_conversation,
    list_bookmarks,
    list_conversations,
    list_messages,
    remove_bookmark,
    update_conversation_title,
    update_reaction,
)

router = APIRouter(prefix="/conversations", tags=["Conversations"])


class CreateConversationRequest(BaseModel):
    title: str = "New Chat"
    topic: str = "general"


class PatchTitleRequest(BaseModel):
    title: str


class ReactionRequest(BaseModel):
    message_id: str
    reaction: Optional[str] = None


class BookmarkRequest(BaseModel):
    message_id: str


@router.get("/bookmarks")
def get_bookmarks(current_user: dict = Depends(get_current_user)):
    token = current_user["access_token"]
    user_id = current_user["user"]["id"]
    return {"bookmarks": list_bookmarks(token, user_id)}


@router.post("/bookmarks")
def create_bookmark(
    payload: BookmarkRequest,
    current_user: dict = Depends(get_current_user),
):
    token = current_user["access_token"]
    user_id = current_user["user"]["id"]
    if not payload.message_id:
        raise HTTPException(status_code=400, detail="message_id is required.")
    bm = add_bookmark(token, user_id, payload.message_id)
    if not bm:
        raise HTTPException(status_code=500, detail="Could not save bookmark.")
    return {"ok": True, "bookmark": bm}


@router.delete("/bookmarks/{message_id}")
def delete_bookmark(
    message_id: str,
    current_user: dict = Depends(get_current_user),
):
    token = current_user["access_token"]
    ok = remove_bookmark(token, message_id)
    if not ok:
        raise HTTPException(status_code=500, detail="Could not remove bookmark.")
    return {"ok": True}


@router.get("")
def get_conversations(current_user: dict = Depends(get_current_user)):
    token = current_user["access_token"]
    user_id = current_user["user"]["id"]
    return {"conversations": list_conversations(token, user_id)}


@router.post("")
def new_conversation(
    payload: CreateConversationRequest,
    current_user: dict = Depends(get_current_user),
):
    token = current_user["access_token"]
    user_id = current_user["user"]["id"]
    valid_topics = {"general", "coding", "education", "science", "business"}
    topic = payload.topic if payload.topic in valid_topics else "general"
    conv = create_conversation(token, user_id, payload.title or "New Chat", topic)
    if not conv:
        raise HTTPException(status_code=500, detail="Failed to create conversation.")
    return conv


@router.get("/{conversation_id}/messages")
def get_messages(
    conversation_id: str,
    current_user: dict = Depends(get_current_user),
):
    token = current_user["access_token"]
    return {"messages": list_messages(token, conversation_id)}


@router.patch("/{conversation_id}/title")
def patch_title(
    conversation_id: str,
    payload: PatchTitleRequest,
    current_user: dict = Depends(get_current_user),
):
    title = (payload.title or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title cannot be empty.")
    token = current_user["access_token"]
    ok = update_conversation_title(token, conversation_id, title)
    if not ok:
        raise HTTPException(status_code=500, detail="Could not update title.")
    return {"ok": True}


@router.delete("/{conversation_id}")
def remove_conversation(
    conversation_id: str,
    current_user: dict = Depends(get_current_user),
):
    token = current_user["access_token"]
    ok = delete_conversation(token, conversation_id)
    if not ok:
        raise HTTPException(status_code=500, detail="Could not delete conversation.")
    return {"ok": True}


@router.post("/messages/reaction")
def react_to_message(
    payload: ReactionRequest,
    current_user: dict = Depends(get_current_user),
):
    token = current_user["access_token"]
    if payload.reaction not in {None, "like", "dislike"}:
        raise HTTPException(status_code=400, detail="Reaction must be 'like', 'dislike', or null.")
    ok = update_reaction(token, payload.message_id, payload.reaction)
    return {"ok": ok}
