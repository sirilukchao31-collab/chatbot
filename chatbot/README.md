# KnowledgeOS Chatbot

Internal AI assistant ที่ใช้ Claude API ตอบคำถามจาก knowledge base ของทีม

## Architecture

```
chatbot/
├── apps/
│   ├── chatbot-web/        # Static frontend (HTML + JS)
│   └── chatbot-api/        # REST API (Python / FastAPI)
├── docker-compose.yml
└── build.sh
```

```
Browser → chatbot-web (Nginx :80)
              ↓ /api/*
         chatbot-api (FastAPI :8000)
              ↓
         Anthropic Claude API
              ↓
         SQLite (chat history)
```

| Service | Tech | Port |
|---------|------|------|
| chatbot-web | Nginx + static HTML | 80 |
| chatbot-api | Python 3.12 / FastAPI | 8000 |
| Database | SQLite (file) | — |

## Run with Docker

```bash
# 1. copy และแก้ไข env
cp apps/chatbot-api/.env.example apps/chatbot-api/.env

# 2. ใส่ ANTHROPIC_API_KEY ใน .env แล้ว build + run
./build.sh
```

เปิด http://localhost เพื่อใช้งาน · API docs ที่ http://localhost:8000/docs

## Run without Docker

```bash
cd apps/chatbot-api
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # แก้ไข ANTHROPIC_API_KEY
uvicorn main:app --reload --port 8000
```

เปิด `apps/chatbot-web/knowledge-chatbot.html` ใน browser

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/register` | สมัครสมาชิก |
| POST | `/auth/login` | เข้าสู่ระบบ |
| GET | `/chat/sessions` | ดู sessions ทั้งหมด |
| POST | `/chat/sessions` | สร้าง session |
| POST | `/chat/message` | ส่งข้อความ → AI ตอบ |
| GET | `/keys/` | จัดการ API keys |

ทุก endpoint ยกเว้น `/auth/*` ต้องส่ง `Authorization: Bearer <token>`

## Environment Variables

| Variable | Description |
|----------|-------------|
| `ANTHROPIC_API_KEY` | Anthropic API key (required) |
| `SECRET_KEY` | JWT secret — เปลี่ยนก่อน deploy |
| `DB_PATH` | Path ของ SQLite file (default: `knowledge.db`) |
| `CLAUDE_MODEL` | Claude model (default: `claude-sonnet-4-20250514`) |
| `JWT_EXPIRY` | อายุ token เป็นวินาที (default: `86400`) |
