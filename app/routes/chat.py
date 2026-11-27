from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from app.services.gemini_service import (
    PROVIDERS,
    delete_user_api_key,
    get_ai_response,
    get_provider_statuses,
    save_user_api_key,
)
from app.services.supabase_service import get_current_user
from app.services.db_service import (
    create_conversation,
    save_message,
    touch_conversation,
    update_conversation_title,
    update_message_content,
    list_messages,
)

router = APIRouter()


# --- Request & Response Models ---
class ChatRequest(BaseModel):
    message: str
    topic: Optional[str] = "general"
    conversation_id: Optional[str] = None
    provider: Optional[str] = "gemini"
    model: Optional[str] = None

class ChatResponse(BaseModel):
    status: str
    response: str
    topic: Optional[str] = None
    error_type: Optional[str] = None
    conversation_id: Optional[str] = None
    message_id: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None


class RegenerateRequest(BaseModel):
    user_message: str
    topic: Optional[str] = "general"
    conversation_id: Optional[str] = None
    assistant_message_id: Optional[str] = None
    provider: Optional[str] = "gemini"
    model: Optional[str] = None


class ApiKeyRequest(BaseModel):
    provider: str
    api_key: str


# --- Provider & API Key Management Endpoints (Protected) ---
@router.get("/ai/providers")
def list_ai_providers(current_user: dict = Depends(get_current_user)):
    """Return supported AI providers, models, and masked key status for the current user."""
    user_id = current_user["user"]["id"]
    return {"providers": get_provider_statuses(user_id)}


@router.put("/ai/keys")
def set_ai_key(payload: ApiKeyRequest, current_user: dict = Depends(get_current_user)):
    """Encrypt and save a user's personal API key for Gemini or Groq."""
    provider = (payload.provider or "").lower().strip()
    if provider not in PROVIDERS:
        raise HTTPException(status_code=400, detail="Unsupported provider.")
    try:
        masked = save_user_api_key(current_user["user"]["id"], provider, payload.api_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "provider": provider, "masked": masked}


@router.delete("/ai/keys/{provider}")
def remove_ai_key(provider: str, current_user: dict = Depends(get_current_user)):
    """Remove a user's personal API key for the given provider."""
    provider_key = (provider or "").lower().strip()
    if provider_key not in PROVIDERS:
        raise HTTPException(status_code=400, detail="Unsupported provider.")
    removed = delete_user_api_key(current_user["user"]["id"], provider_key)
    return {"ok": True, "removed": removed}


# --- Main Chat Endpoint (Protected) ---
@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest, current_user: dict = Depends(get_current_user)):
    """
    Main AI chat endpoint.
    
    - Accepts a user message, optional topic, optional conversation_id, and provider/model
    - Saves user message + AI response to Supabase (Phase 3)
    - Routes to selected provider (Gemini or Groq) without silent fallback (Phase 4)
    
    Topics: general | coding | education | science | business
    """
    token = current_user["access_token"]
    user_id = current_user["user"]["id"]
    topic = request.topic or "general"
    provider = (request.provider or "gemini").lower().strip()
    model = request.model
    conv_id = request.conversation_id

    # Create conversation if none provided
    if not conv_id:
        conv = create_conversation(token, user_id, "New Chat", topic)
        conv_id = conv["id"] if conv else None

    # Save user message
    if conv_id:
        save_message(token, conv_id, user_id, "user", request.message)

    # Get AI response from the selected provider
    result = get_ai_response(
        user_message=request.message,
        topic=topic,
        provider=provider,
        model=model,
        user_id=user_id,
    )

    # Save AI response
    ai_msg_id = None
    if conv_id:
        saved_ai = save_message(
            token, conv_id, user_id, "assistant",
            result.get("response", ""),
            error_type=result.get("error_type"),
        )
        ai_msg_id = saved_ai["id"] if saved_ai else None
        # Title from first user message
        existing = list_messages(token, conv_id)
        if len(existing) <= 2:  # just saved user + assistant = first exchange
            title = request.message.strip()[:80]
            if title:
                update_conversation_title(token, conv_id, title)
        touch_conversation(token, conv_id)

    return {**result, "conversation_id": conv_id, "message_id": ai_msg_id, "provider": provider, "model": model}


@router.post("/chat/regenerate", response_model=ChatResponse)
def regenerate_chat(request: RegenerateRequest, current_user: dict = Depends(get_current_user)):
    """Regenerate an AI response for an existing user message without duplicating it."""
    token = current_user["access_token"]
    user_id = current_user["user"]["id"]
    topic = request.topic or "general"
    provider = (request.provider or "gemini").lower().strip()
    model = request.model
    conv_id = request.conversation_id
    msg_id = request.assistant_message_id

    result = get_ai_response(
        user_message=request.user_message,
        topic=topic,
        provider=provider,
        model=model,
        user_id=user_id,
    )

    if conv_id:
        if msg_id:
            update_message_content(
                token, msg_id,
                result.get("response", ""),
                error_type=result.get("error_type"),
            )
        else:
            saved_ai = save_message(
                token, conv_id, user_id, "assistant",
                result.get("response", ""),
                error_type=result.get("error_type"),
            )
            msg_id = saved_ai["id"] if saved_ai else None
        touch_conversation(token, conv_id)

    return {**result, "conversation_id": conv_id, "message_id": msg_id, "provider": provider, "model": model}


# --- Test endpoint: Identify bad prompts (Q1) ---
@router.post("/chat/test-prompts")
def test_problem_prompts():
    """
    Tests the 4 problem prompt types from Q1 of the assignment.
    Returns responses for each and flags the issues.
    """
    test_cases = [
        {
            "type": "Very General Question",
            "prompt": "Tell me everything.",
        },
        {
            "type": "Unclear Expected Response",
            "prompt": "Tell me about Python.",
        },
        {
            "type": "Requests Too Much Info",
            "prompt": "Explain all programming languages, their history, use cases, syntax, pros and cons.",
        },
        {
            "type": "No Structure Specified",
            "prompt": "What is machine learning?",
        },
    ]

    results = []
    for case in test_cases:
        response = get_ai_response(case["prompt"])
        results.append({
            "prompt_type": case["type"],
            "prompt": case["prompt"],
            "response": response.get("response", ""),
            "status": response.get("status")
        })

    return {"test_results": results}


# --- Improve prompt endpoint (Q3) ---
@router.get("/chat/improved-prompts")
def improved_prompts():
    """
    Returns the original vs improved prompts from Q3 of the assignment.
    """
    return {
        "prompts": [
            {
                "original": "Tell me about Java.",
                "improved": "Explain Java programming language for a beginner. Include: what it is, where it's used, key features, and a simple 'Hello World' code example.",
                "reason": "Added audience level, specific sub-topics, and requested a code example."
            },
            {
                "original": "Write an email.",
                "improved": "Write a professional email to a client apologizing for a delayed project delivery. Keep it polite, under 150 words, and include a proposed new deadline of 2 weeks.",
                "reason": "Added recipient, purpose, tone, length limit, and specific content."
            },
            {
                "original": "Explain AI.",
                "improved": "Explain Artificial Intelligence to a 10th grade student in simple terms. Cover what AI is, 3 real-world examples of AI we use daily, and how it differs from normal software. Use bullet points.",
                "reason": "Added audience, structure, examples count, and formatting instruction."
            }
        ]
    }
