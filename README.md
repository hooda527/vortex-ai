# 🌀 Vortex AI Backend

A **FastAPI-powered AI chatbot backend** built for the Gen AI Assignment – Module 9: Improving AI Applications.

---

## 📁 Project Structure

```
vortex/
├── app/
│   ├── __init__.py          # FastAPI app + middleware
│   ├── routes/
│   │   ├── chat.py          # Chat endpoints (Q1, Q3, Q5)
│   │   └── health.py        # Health check endpoint
│   ├── services/
│   │   └── gemini_service.py  # Gemini API + error handling (Q4)
│   └── utils/
│       └── prompt_builder.py  # Structured prompt builder (Q2, Q3)
├── main.py                  # Entry point
├── requirements.txt         # Python dependencies
├── .env                     # API key (DO NOT SHARE)
├── run.bat                  # One-click launcher (Windows)
└── README.md
```

---

## 🚀 Setup & Run

### Step 1 — Get a Gemini API Key
1. Go to [https://aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)
2. Create a free API key

### Step 2 — Add your API Key
Open `.env` and replace the placeholder:
```
GEMINI_API_KEY=your_actual_key_here
```

### Step 3 — Run the server
Double-click `run.bat` **or** open a terminal in this folder and run:
```bash
pip install -r requirements.txt
python main.py
```

### Step 4 — Open in browser
- **API Home:** http://localhost:8000
- **Interactive Docs (Swagger):** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/api/health

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Welcome message |
| GET | `/api/health` | Check server + API key status |
| POST | `/api/chat` | Main AI chat endpoint |
| POST | `/api/chat/test-prompts` | Test Q1 problem prompts |
| GET | `/api/chat/improved-prompts` | View Q3 improved prompts |

---

## 💬 Example Usage

### Chat Request
```json
POST /api/chat
{
  "message": "Explain Python loops for a beginner",
  "topic": "education"
}
```

### Chat Response
```json
{
  "status": "success",
  "response": "## Python Loops\n\n**What is a loop?**\n...",
  "topic": "education"
}
```

### Topics Available
- `general` — Any topic
- `coding` — Programming and development
- `education` — Step-by-step explanations for students
- `science` — Scientific concepts with analogies
- `business` — Business and finance

---

## 🔧 Assignment Coverage

| Question | Feature |
|----------|---------|
| Q1 | `/api/chat/test-prompts` — Tests 4 problem prompt types |
| Q2 | `prompt_builder.py` — Structured formatting rules |
| Q3 | `/api/chat/improved-prompts` — Original vs improved prompts |
| Q4 | `gemini_service.py` — Handles empty, invalid, API errors |
| Q5 | Full chatbot with clean UX, error handling, and focused responses |

---

## ⚠️ Notes
- Never share your `.env` file or commit it to GitHub
- The `.env` file is listed in `.gitignore` by default
