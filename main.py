import os
import uvicorn
from app import app

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8001"))
    is_render = bool(os.getenv("RENDER") or os.getenv("PORT"))
    uvicorn.run(
        "main:app",
        host="0.0.0.0" if is_render else "127.0.0.1",
        port=port,
        reload=not is_render,
    )
