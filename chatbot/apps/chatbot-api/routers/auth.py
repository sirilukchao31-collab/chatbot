from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, EmailStr
from database import get_db
import aiosqlite
import bcrypt
import jwt
import uuid
import time
import os

router = APIRouter()
SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret-in-production")
JWT_EXPIRY = int(os.getenv("JWT_EXPIRY", 86400))  # 24h default

class RegisterRequest(BaseModel):
    username: str
    email: EmailStr
    password: str

class LoginRequest(BaseModel):
    username: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    username: str

def create_token(user_id: str, username: str) -> str:
    payload = {
        "sub": user_id,
        "username": username,
        "iat": time.time(),
        "exp": time.time() + JWT_EXPIRY,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")

def verify_token(token: str) -> dict:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def get_current_user(
    request_or_token: str = None,
    db: aiosqlite.Connection = Depends(get_db)
):
    from fastapi import Request
    # Support both header auth and direct token
    from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
    from fastapi import Security
    raise HTTPException(status_code=401, detail="Not authenticated")

# Reusable dependency
from fastapi import Header

async def require_auth(
    authorization: str = Header(None),
    db: aiosqlite.Connection = Depends(get_db)
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    token = authorization.split(" ", 1)[1]

    # Try JWT first
    try:
        payload = verify_token(token)
        return {"user_id": payload["sub"], "username": payload["username"], "auth_type": "jwt"}
    except HTTPException:
        pass

    # Try API key
    import hashlib
    key_hash = hashlib.sha256(token.encode()).hexdigest()
    async with db.execute(
        "SELECT ak.user_id, u.username FROM api_keys ak JOIN users u ON ak.user_id = u.id "
        "WHERE ak.key_hash = ? AND ak.is_active = 1", (key_hash,)
    ) as cur:
        row = await cur.fetchone()
    if row:
        await db.execute(
            "UPDATE api_keys SET last_used = ? WHERE key_hash = ?", (time.time(), key_hash)
        )
        await db.commit()
        return {"user_id": row[0], "username": row[1], "auth_type": "api_key"}

    raise HTTPException(status_code=401, detail="Invalid credentials")


@router.post("/register", response_model=TokenResponse)
async def register(body: RegisterRequest, db: aiosqlite.Connection = Depends(get_db)):
    # Check duplicate
    async with db.execute(
        "SELECT id FROM users WHERE username = ? OR email = ?", (body.username, body.email)
    ) as cur:
        if await cur.fetchone():
            raise HTTPException(status_code=400, detail="Username or email already exists")

    pw_hash = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode()
    user_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO users (id, username, email, password) VALUES (?, ?, ?, ?)",
        (user_id, body.username, body.email, pw_hash)
    )
    await db.commit()

    token = create_token(user_id, body.username)
    return TokenResponse(access_token=token, expires_in=JWT_EXPIRY, user_id=user_id, username=body.username)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: aiosqlite.Connection = Depends(get_db)):
    async with db.execute(
        "SELECT id, username, password FROM users WHERE username = ?", (body.username,)
    ) as cur:
        row = await cur.fetchone()

    if not row or not bcrypt.checkpw(body.password.encode(), row[2].encode()):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_token(row[0], row[1])
    return TokenResponse(access_token=token, expires_in=JWT_EXPIRY, user_id=row[0], username=row[1])


@router.get("/me")
async def me(user=Depends(require_auth)):
    return user
