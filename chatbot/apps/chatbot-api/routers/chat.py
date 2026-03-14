from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from database import get_db
from routers.auth import require_auth
import aiosqlite
import httpx
import json
import uuid
import time
import os

router = APIRouter()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "1024"))

SYSTEM_PROMPT = """You are KnowledgeOS, an intelligent internal knowledge assistant for a software development team.

When answering:
- Always cite which source the information came from using [SourceName] notation
- Be concise but thorough
- Format responses clearly with headers or bullet points when appropriate
- If you don't have specific information, say so and suggest where to look
- Respond in the same language as the user (Thai or English)
- For technical questions, include code examples when helpful"""


# ─── Session endpoints ──────────────────────────────────────────────────────

class CreateSessionRequest(BaseModel):
    title: str = "New Chat"

@router.get("/sessions")
async def list_sessions(
    user=Depends(require_auth),
    db: aiosqlite.Connection = Depends(get_db)
):
    async with db.execute(
        "SELECT id, title, created_at, updated_at FROM sessions "
        "WHERE user_id = ? ORDER BY updated_at DESC LIMIT 50",
        (user["user_id"],)
    ) as cur:
        rows = await cur.fetchall()
    return [{"id": r[0], "title": r[1], "created_at": r[2], "updated_at": r[3]} for r in rows]


@router.post("/sessions")
async def create_session(
    body: CreateSessionRequest,
    user=Depends(require_auth),
    db: aiosqlite.Connection = Depends(get_db)
):
    session_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO sessions (id, user_id, title) VALUES (?, ?, ?)",
        (session_id, user["user_id"], body.title)
    )
    await db.commit()
    return {"id": session_id, "title": body.title}


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    user=Depends(require_auth),
    db: aiosqlite.Connection = Depends(get_db)
):
    async with db.execute(
        "SELECT id FROM sessions WHERE id = ? AND user_id = ?",
        (session_id, user["user_id"])
    ) as cur:
        if not await cur.fetchone():
            raise HTTPException(status_code=404, detail="Session not found")
    await db.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
    await db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    await db.commit()
    return {"message": "Session deleted"}


# ─── Message endpoints ───────────────────────────────────────────────────────

@router.get("/sessions/{session_id}/messages")
async def get_messages(
    session_id: str,
    user=Depends(require_auth),
    db: aiosqlite.Connection = Depends(get_db)
):
    # Verify ownership
    async with db.execute(
        "SELECT id FROM sessions WHERE id = ? AND user_id = ?",
        (session_id, user["user_id"])
    ) as cur:
        if not await cur.fetchone():
            raise HTTPException(status_code=404, detail="Session not found")

    async with db.execute(
        "SELECT id, role, content, sources, created_at FROM messages "
        "WHERE session_id = ? ORDER BY created_at ASC",
        (session_id,)
    ) as cur:
        rows = await cur.fetchall()

    return [
        {
            "id": r[0], "role": r[1], "content": r[2],
            "sources": json.loads(r[3]), "created_at": r[4]
        }
        for r in rows
    ]


class SendMessageRequest(BaseModel):
    session_id: str
    content: str
    sources: list[str] = ["Confluence", "Notion", "GitHub Wiki"]
    stream: bool = False


@router.post("/message")
async def send_message(
    body: SendMessageRequest,
    user=Depends(require_auth),
    db: aiosqlite.Connection = Depends(get_db)
):
    api_key = ANTHROPIC_API_KEY
    if not api_key:
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY not configured on server")

    # Verify session ownership
    async with db.execute(
        "SELECT id FROM sessions WHERE id = ? AND user_id = ?",
        (body.session_id, user["user_id"])
    ) as cur:
        if not await cur.fetchone():
            raise HTTPException(status_code=404, detail="Session not found")

    # Load history (last 20 messages)
    async with db.execute(
        "SELECT role, content FROM messages WHERE session_id = ? "
        "ORDER BY created_at ASC LIMIT 20",
        (body.session_id,)
    ) as cur:
        history = [{"role": r[0], "content": r[1]} for r in await cur.fetchall()]

    # Save user message
    user_msg_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO messages (id, session_id, role, content, sources) VALUES (?, ?, 'user', ?, '[]')",
        (user_msg_id, body.session_id, body.content)
    )
    # Update session title if it's the first message
    if not history:
        title = body.content[:50] + ("..." if len(body.content) > 50 else "")
        await db.execute("UPDATE sessions SET title = ? WHERE id = ?", (title, body.session_id))
    await db.execute(
        "UPDATE sessions SET updated_at = ? WHERE id = ?", (time.time(), body.session_id)
    )
    await db.commit()

    history.append({"role": "user", "content": body.content})

    system = SYSTEM_PROMPT + f"\n\nActive knowledge sources: {', '.join(body.sources)}"

    # Non-streaming response
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": CLAUDE_MODEL,
                "max_tokens": MAX_TOKENS,
                "system": system,
                "messages": history,
            }
        )

    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Claude API error: {resp.text}")

    data = resp.json()
    reply = data["content"][0]["text"]

    # Detect which sources were referenced
    used_sources = [s for s in body.sources if f"[{s}]" in reply or s.lower() in reply.lower()]

    # Save assistant message
    ai_msg_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO messages (id, session_id, role, content, sources) VALUES (?, ?, 'assistant', ?, ?)",
        (ai_msg_id, body.session_id, reply, json.dumps(used_sources))
    )
    await db.commit()

    return {
        "id": ai_msg_id,
        "role": "assistant",
        "content": reply,
        "sources": used_sources,
        "created_at": time.time(),
        "usage": data.get("usage", {}),
    }
