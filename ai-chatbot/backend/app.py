# backend/app.py
"""Enterprise backend with ChromaDB-backed semantic RAG, Whisper transcription, TTS, SQLite auth, usage accounting, and persistence."""

import os, time, uuid, sqlite3, json, logging
from fastapi import FastAPI, HTTPException, UploadFile, File, Header
from pydantic import BaseModel
from typing import Optional, List
import openai
import jwt
from hashlib import sha256

logging.basicConfig(level=logging.INFO)

# =========================
# ENV & CONFIG
# =========================
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
JWT_SECRET = os.getenv("JWT_SECRET", "devsecret")

if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY not set")

openai.api_key = OPENAI_API_KEY

# =========================
# DATABASE
# =========================
DB_PATH = os.path.join(os.getcwd(), "backend.db")
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE,
    password_hash TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    tokens INTEGER,
    cost REAL,
    ts INTEGER
)
""")

conn.commit()

# =========================
# FASTAPI APP
# =========================
app = FastAPI(title="AI Chatbot Backend")

# ✅ NEW ROOT ROUTE (THIS FIXES YOUR ISSUE)
@app.get("/")
def root():
    return {
        "status": "ok",
        "message": "AI Chatbot backend is running",
        "docs": "/docs"
    }

# =========================
# CHROMADB
# =========================
CHROMA_AVAILABLE = False
collection = None

try:
    import chromadb
    from chromadb.config import Settings

    CHROMA_PERSIST_DIR = os.path.join(os.getcwd(), "chroma_db")
    client = chromadb.Client(
        Settings(
            chroma_db_impl="duckdb+parquet",
            persist_directory=CHROMA_PERSIST_DIR
        )
    )

    collection = client.get_or_create_collection(name="chat_kb")
    CHROMA_AVAILABLE = True
except Exception as e:
    logging.warning(f"ChromaDB disabled: {e}")

# =========================
# AUTH UTILS
# =========================
def hash_password(pw: str) -> str:
    return sha256(pw.encode()).hexdigest()

def create_jwt(user_id: int) -> str:
    return jwt.encode({"uid": user_id, "iat": int(time.time())}, JWT_SECRET, algorithm="HS256")

def verify_jwt(token: str) -> int:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return int(payload["uid"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")

def add_usage(user_id: int, tokens: int, cost: float):
    cur.execute(
        "INSERT INTO usage (user_id, tokens, cost, ts) VALUES (?,?,?,?)",
        (user_id, tokens, cost, int(time.time()))
    )
    conn.commit()

# =========================
# MODELS
# =========================
class RegisterModel(BaseModel):
    username: str
    password: str

class LoginModel(BaseModel):
    username: str
    password: str

class ChatModel(BaseModel):
    text: str
    personality: Optional[str] = "friendly"

# =========================
# ROUTES
# =========================
@app.post("/register")
def register(data: RegisterModel):
    try:
        cur.execute(
            "INSERT INTO users (username, password_hash) VALUES (?,?)",
            (data.username, hash_password(data.password))
        )
        conn.commit()
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/login")
def login(data: LoginModel):
    cur.execute(
        "SELECT id, password_hash FROM users WHERE username=?",
        (data.username,)
    )
    row = cur.fetchone()

    if not row or row[1] != hash_password(data.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    return {"token": create_jwt(row[0])}

# =========================
# EMBEDDINGS
# =========================
def embed_text(text: str) -> List[float]:
    resp = openai.Embedding.create(
        model="text-embedding-3-small",
        input=text
    )
    return resp["data"][0]["embedding"]

def semantic_search(query: str, topk: int = 3):
    if not collection:
        return []

    qemb = embed_text(query)
    results = collection.query(
        query_embeddings=[qemb],
        n_results=topk,
        include=["documents"]
    )

    return results["documents"][0] if results["documents"] else []

PERSONALITY_PROMPTS = {
    "friendly": "You are a friendly assistant.",
    "professional": "You are a professional assistant.",
    "sarcastic": "You are witty but helpful.",
    "motivational": "You are motivational and encouraging."
}

@app.post("/chat")
def chat(model: ChatModel, authorization: Optional[str] = Header(None)):
    user_id = None
    if authorization:
        try:
            user_id = verify_jwt(authorization.replace("Bearer ", ""))
        except:
            pass

    docs = semantic_search(model.text)
    context = "\n".join(docs)

    system_prompt = PERSONALITY_PROMPTS.get(
        model.personality, PERSONALITY_PROMPTS["friendly"]
    ) + "\n" + context

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": model.text}
    ]

    resp = openai.ChatCompletion.create(
        model=os.getenv("OPENAI_MODEL", "gpt-3.5-turbo"),
        messages=messages,
        temperature=0.6,
        max_tokens=600
    )

    reply = resp["choices"][0]["message"]["content"]
    usage = resp.get("usage", {})

    if user_id:
        add_usage(user_id, usage.get("total_tokens", 0), 0.0)

    return {"reply": reply}
