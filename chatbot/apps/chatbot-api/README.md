# KnowledgeOS Backend API

FastAPI backend สำหรับ Internal Knowledge Chatbot พร้อม Auth, API Keys, Chat History และ Rate Limiting

## Stack
- **FastAPI** — web framework
- **SQLite + aiosqlite** — database (async)
- **bcrypt** — password hashing
- **PyJWT** — JSON Web Tokens
- **httpx** — async HTTP client สำหรับ Claude API

---

## Setup

### 1. ติดตั้ง dependencies
```bash
pip install -r requirements.txt
```

### 2. ตั้งค่า environment variables
```bash
cp .env.example .env
# แก้ไข .env ใส่ค่าจริง
```

### 3. รัน server
```bash
uvicorn main:app --reload --port 8000
```

เปิด API docs ที่ http://localhost:8000/docs

---

## API Endpoints

### Auth
| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/register` | สมัครสมาชิก |
| POST | `/auth/login` | เข้าสู่ระบบ → ได้ JWT token |
| GET | `/auth/me` | ข้อมูล user ปัจจุบัน |

### API Keys
| Method | Path | Description |
|--------|------|-------------|
| GET | `/keys/` | ดู API keys ทั้งหมด |
| POST | `/keys/` | สร้าง API key ใหม่ |
| DELETE | `/keys/{id}` | ยกเลิก API key |

### Chat
| Method | Path | Description |
|--------|------|-------------|
| GET | `/chat/sessions` | ดู chat sessions ทั้งหมด |
| POST | `/chat/sessions` | สร้าง session ใหม่ |
| DELETE | `/chat/sessions/{id}` | ลบ session |
| GET | `/chat/sessions/{id}/messages` | ดูข้อความใน session |
| POST | `/chat/message` | ส่งข้อความ → AI ตอบกลับ |

---

## Authentication

ทุก endpoint (ยกเว้น `/auth/*`) ต้องส่ง header:

```
Authorization: Bearer <jwt_token>
# หรือ
Authorization: Bearer <api_key>
```

---

## Rate Limits

| Path | Limit |
|------|-------|
| `/chat/*` | 30 requests/นาที |
| `/auth/*` | 10 requests/นาที |
| `/keys/*` | 20 requests/นาที |
| อื่นๆ | 100 requests/นาที |

Response headers จะมี `X-RateLimit-Limit` และ `X-RateLimit-Remaining`

---

## ตัวอย่างการใช้งาน

### 1. Register + Login
```bash
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"dev1","email":"dev1@company.com","password":"secret123"}'

# Response: {"access_token": "eyJ...", "user_id": "...", ...}
```

### 2. สร้าง Chat Session
```bash
curl -X POST http://localhost:8000/chat/sessions \
  -H "Authorization: Bearer eyJ..." \
  -H "Content-Type: application/json" \
  -d '{"title": "ถามเรื่อง Deployment"}'
```

### 3. ส่งข้อความ
```bash
curl -X POST http://localhost:8000/chat/message \
  -H "Authorization: Bearer eyJ..." \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "<session_id>",
    "content": "deployment pipeline เราใช้อะไร?",
    "sources": ["Confluence", "GitHub Wiki"]
  }'
```

### 4. สร้าง API Key
```bash
curl -X POST http://localhost:8000/keys/ \
  -H "Authorization: Bearer eyJ..." \
  -H "Content-Type: application/json" \
  -d '{"name": "Frontend App"}'

# key จะแสดงครั้งเดียวเท่านั้น
```

---

## Project Structure
```
knowledge-backend/
├── main.py          # FastAPI app + CORS + middleware
├── database.py      # SQLite init + get_db dependency
├── middleware.py    # Rate limiting middleware
├── requirements.txt
├── .env.example
└── routers/
    ├── auth.py      # Register, Login, JWT
    ├── keys.py      # API Key CRUD
    └── chat.py      # Sessions + Messages + Claude proxy
```
