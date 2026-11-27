from fastapi import APIRouter
import os
from dotenv import load_dotenv
from app.services.supabase_service import is_supabase_configured

load_dotenv()
router = APIRouter()


@router.get("/health")
def health_check():
    """Check if the API is running and API key is configured."""
    load_dotenv(override=True)
    api_key = os.getenv("GEMINI_API_KEY", "")
    key_configured = bool(api_key) and api_key != "your_gemini_api_key_here"
    supabase_ready = is_supabase_configured()

    return {
        "status": "running",
        "api_key_configured": key_configured,
        "supabase_configured": supabase_ready,
        "message": "✅ Vortex AI Backend is live!" if key_configured else "⚠️ Running but API key not set."
    }
