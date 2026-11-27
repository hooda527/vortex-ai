from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel
from app.services.supabase_service import (
    ACCESS_COOKIE,
    clear_auth_cookies,
    delete_user_avatar,
    fetch_user_and_profile,
    get_current_user,
    set_auth_cookies,
    supabase_login,
    supabase_logout,
    supabase_signup,
    upload_user_avatar,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


class SignupRequest(BaseModel):
    email: str
    password: str
    full_name: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/signup")
def signup(payload: SignupRequest, response: Response):
    email = payload.email.strip()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    if not payload.full_name.strip():
        raise HTTPException(status_code=400, detail="Please enter your full name.")

    data = supabase_signup(email, payload.password, payload.full_name)

    # Supabase returns access_token immediately if email confirmation is disabled
    access_token = data.get("access_token")
    refresh_token = data.get("refresh_token")
    if access_token and refresh_token:
        set_auth_cookies(response, access_token, refresh_token)
        session_info = fetch_user_and_profile(access_token) or {}
        return {
            "status": "authenticated",
            "email_confirmation_required": False,
            "message": "Account created and signed in!",
            "user": session_info.get("user") or data.get("user"),
            "profile": session_info.get("profile"),
        }

    return {
        "status": "pending_confirmation",
        "email_confirmation_required": True,
        "message": "Account created! Please check your email to confirm your address before signing in.",
        "user": data.get("user"),
    }


@router.post("/login")
def login(payload: LoginRequest, response: Response):
    email = payload.email.strip()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if not payload.password:
        raise HTTPException(status_code=400, detail="Please enter your password.")

    data = supabase_login(email, payload.password)
    access_token = data.get("access_token")
    refresh_token = data.get("refresh_token")
    if not access_token or not refresh_token:
        raise HTTPException(status_code=401, detail="Login failed. Please try again.")

    set_auth_cookies(response, access_token, refresh_token)
    session_info = fetch_user_and_profile(access_token) or {}
    return {
        "status": "authenticated",
        "message": "Signed in successfully.",
        "user": session_info.get("user") or data.get("user"),
        "profile": session_info.get("profile"),
    }


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(ACCESS_COOKIE, "")
    if token:
        supabase_logout(token)
    clear_auth_cookies(response)
    return {"status": "logged_out", "message": "Signed out successfully."}


@router.get("/me")
def me(current_user: dict = Depends(get_current_user)):
    user = current_user["user"]
    profile = current_user.get("profile") or {}
    return {
        "authenticated": True,
        "user": {
            "id": user.get("id"),
            "email": user.get("email"),
        },
        "profile": {
            "id": profile.get("id") or user.get("id"),
            "full_name": profile.get("full_name") or user.get("user_metadata", {}).get("full_name") or "Vortex User",
            "avatar_url": profile.get("avatar_url"),
            "created_at": profile.get("created_at"),
        },
    }


MAX_AVATAR_BYTES = 5 * 1024 * 1024  # 5 MB


def _detect_image_format(data: bytes) -> tuple[str, str]:
    """Verify image magic bytes for JPG/JPEG, PNG, or WEBP."""
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "jpg", "image/jpeg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    raise HTTPException(
        status_code=400,
        detail="Unsupported image format. Please upload a JPG, JPEG, PNG, or WEBP file.",
    )


@router.post("/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    allowed_types = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
    if file.content_type and file.content_type.lower() not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Allowed formats: JPG, JPEG, PNG, WEBP.",
        )

    data = await file.read(MAX_AVATAR_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(data) > MAX_AVATAR_BYTES:
        raise HTTPException(status_code=400, detail="Image exceeds the maximum 5 MB size limit.")

    ext, content_type = _detect_image_format(data)
    user = current_user["user"]
    profile = current_user.get("profile") or {}
    full_name = profile.get("full_name") or user.get("user_metadata", {}).get("full_name") or "Vortex User"

    avatar_url = upload_user_avatar(
        access_token=current_user["access_token"],
        user_id=user["id"],
        file_bytes=data,
        content_type=content_type,
        ext=ext,
        full_name=full_name,
    )
    return {"status": "ok", "avatar_url": avatar_url}


@router.delete("/avatar")
def remove_avatar(current_user: dict = Depends(get_current_user)):
    user = current_user["user"]
    delete_user_avatar(access_token=current_user["access_token"], user_id=user["id"])
    return {"status": "ok", "avatar_url": None}
