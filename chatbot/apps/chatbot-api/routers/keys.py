from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from database import get_db
from routers.auth import require_auth
import aiosqlite
import hashlib
import secrets
import uuid
import time

router = APIRouter()

class CreateKeyRequest(BaseModel):
    name: str

class KeyResponse(BaseModel):
    id: str
    name: str
    key_prefix: str
    last_used: float | None
    created_at: float
    is_active: bool

class CreateKeyResponse(KeyResponse):
    key: str  # Only returned on creation


@router.get("/", response_model=list[KeyResponse])
async def list_keys(
    user=Depends(require_auth),
    db: aiosqlite.Connection = Depends(get_db)
):
    async with db.execute(
        "SELECT id, name, key_prefix, last_used, created_at, is_active "
        "FROM api_keys WHERE user_id = ? ORDER BY created_at DESC",
        (user["user_id"],)
    ) as cur:
        rows = await cur.fetchall()
    return [
        KeyResponse(
            id=r[0], name=r[1], key_prefix=r[2],
            last_used=r[3], created_at=r[4], is_active=bool(r[5])
        )
        for r in rows
    ]


@router.post("/", response_model=CreateKeyResponse)
async def create_key(
    body: CreateKeyRequest,
    user=Depends(require_auth),
    db: aiosqlite.Connection = Depends(get_db)
):
    # Check limit (max 10 keys per user)
    async with db.execute(
        "SELECT COUNT(*) FROM api_keys WHERE user_id = ? AND is_active = 1",
        (user["user_id"],)
    ) as cur:
        count = (await cur.fetchone())[0]
    if count >= 10:
        raise HTTPException(status_code=400, detail="Maximum 10 active API keys allowed")

    raw_key = "kos_" + secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    key_prefix = raw_key[:12] + "..."
    key_id = str(uuid.uuid4())

    await db.execute(
        "INSERT INTO api_keys (id, user_id, name, key_hash, key_prefix) VALUES (?, ?, ?, ?, ?)",
        (key_id, user["user_id"], body.name, key_hash, key_prefix)
    )
    await db.commit()

    return CreateKeyResponse(
        id=key_id, name=body.name, key_prefix=key_prefix,
        last_used=None, created_at=time.time(), is_active=True,
        key=raw_key  # Shown ONCE only
    )


@router.delete("/{key_id}")
async def revoke_key(
    key_id: str,
    user=Depends(require_auth),
    db: aiosqlite.Connection = Depends(get_db)
):
    async with db.execute(
        "SELECT id FROM api_keys WHERE id = ? AND user_id = ?",
        (key_id, user["user_id"])
    ) as cur:
        if not await cur.fetchone():
            raise HTTPException(status_code=404, detail="API key not found")

    await db.execute("UPDATE api_keys SET is_active = 0 WHERE id = ?", (key_id,))
    await db.commit()
    return {"message": "API key revoked"}
