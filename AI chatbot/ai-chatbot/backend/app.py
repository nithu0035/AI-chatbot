# backend/app.py
"""Enterprise backend with ChromaDB-backed semantic RAG, Whisper transcription, TTS, SQLite auth, usage accounting, and persistence."""
import os, time, uuid, sqlite3, json, logging
from fastapi import FastAPI, HTTPException, UploadFile, File, Header, Depends
from pydantic import BaseModel
from typing import Optional, List
import openai
import jwt
from hashlib import sha256

logging.basicConfig(level=logging.INFO)
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
JWT_SECRET = os.getenv('JWT_SECRET','devsecret')
if not OPENAI_API_KEY:
    raise RuntimeError('OPENAI_API_KEY not set')
openai.api_key = OPENAI_API_KEY

# Try to import chromadb
CHROMA_AVAILABLE = False
try:
    import chromadb
    from chromadb.config import Settings
    CHROMA_AVAILABLE = True
except Exception as e:
    CHROMA_AVAILABLE = False

DB_PATH = os.path.join(os.getcwd(),'backend.db')
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cur = conn.cursor()
# simple user table and usage table
cur.execute('''CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password_hash TEXT)''')
cur.execute('''CREATE TABLE IF NOT EXISTS usage (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, tokens INTEGER, cost REAL, ts INTEGER)''')
conn.commit()

app = FastAPI(title='AI Chatbot Enterprise — Final')

# chroma setup
CHROMA_PERSIST_DIR = os.path.join(os.getcwd(),'chroma_db')
if CHROMA_AVAILABLE:
    client = chromadb.Client(Settings(chroma_db_impl="duckdb+parquet", persist_directory=CHROMA_PERSIST_DIR))
    collection_name = "chat_kb"
    try:
        collection = client.get_collection(name=collection_name)
    except Exception:
        collection = client.create_collection(name=collection_name)
else:
    collection = None

# simple auth utils
def hash_password(pw: str) -> str:
    return sha256(pw.encode()).hexdigest()
def create_jwt(user_id: int) -> str:
    return jwt.encode({'uid': user_id, 'iat': int(time.time())}, JWT_SECRET, algorithm='HS256')
def verify_jwt(token: str) -> int:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
        return int(payload.get('uid'))
    except Exception as e:
        raise HTTPException(status_code=401, detail='Invalid token')

def add_usage(user_id:int, tokens:int, cost:float):
    cur.execute('INSERT INTO usage (user_id,tokens,cost,ts) VALUES (?,?,?,?)', (user_id, tokens, cost, int(time.time())))
    conn.commit()

class RegisterModel(BaseModel):
    username: str
    password: str
class LoginModel(BaseModel):
    username: str
    password: str
class ChatModel(BaseModel):
    text: str
    personality: Optional[str] = 'friendly'

@app.post('/register')
def register(data: RegisterModel):
    try:
        cur.execute('INSERT INTO users (username,password_hash) VALUES (?,?)', (data.username, hash_password(data.password)))
        conn.commit()
        return {'status':'ok'}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post('/login')
def login(data: LoginModel):
    cur.execute('SELECT id,password_hash FROM users WHERE username=?', (data.username,))
    row = cur.fetchone()
    if not row or row[1] != hash_password(data.password):
        raise HTTPException(status_code=401, detail='Invalid creds')
    token = create_jwt(row[0])
    return {'token': token}

# Embedding utilities
def embed_text(text: str) -> List[float]:
    resp = openai.Embedding.create(model='text-embedding-3-small', input=text)
    return resp['data'][0]['embedding']

def add_to_kb(text: str, metadata: dict = None):
    if collection is not None:
        emb = embed_text(text)
        uid = str(uuid.uuid4())
        collection.add(documents=[text], metadatas=[metadata or {}], ids=[uid], embeddings=[emb])
        return uid
    else:
        # fallback: save to local file-based store
        fname = os.path.join(os.getcwd(),'kb_store.txt')
        with open(fname,'a', encoding='utf-8') as f:
            f.write(json.dumps({'id': str(uuid.uuid4()), 'text': text, 'meta': metadata or {}}) + '\n')
        return 'local-'+str(uuid.uuid4())

def semantic_search(query: str, topk: int = 3):
    if collection is not None:
        qemb = embed_text(query)
        results = collection.query(query_embeddings=[qemb], n_results=topk, include=['documents','metadatas','distances'])
        docs = []
        for i in range(len(results['documents'][0])):
            docs.append({'id': results['ids'][0][i], 'text': results['documents'][0][i], 'meta': results['metadatas'][0][i], 'dist': results['distances'][0][i]})
        return docs
    else:
        # naive fallback: keyword match from kb_store.txt
        fname = os.path.join(os.getcwd(),'kb_store.txt')
        if not os.path.exists(fname):
            return []
        qterms = set(query.lower().split())
        scored = []
        with open(fname,'r',encoding='utf-8') as f:
            for line in f:
                try:
                    rec = json.loads(line.strip())
                except:
                    continue
                terms = set(rec.get('text','').lower().split())
                score = len(qterms & terms)
                if score>0:
                    scored.append((score, rec))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [s[1] for s in scored[:topk]]

PERSONALITY_PROMPTS = {
    'friendly': 'You are a friendly helpful assistant. Keep answers warm and concise.',
    'professional': 'You are a professional assistant. Use formal and structured responses.',
    'sarcastic': 'You are witty and lightly sarcastic. Helpful but with humor. Never be offensive.',
    'motivational': 'You are motivational and encouraging. Provide steps and uplift the user.'
}

@app.post('/upload_kb')
async def upload_kb(file: UploadFile = File(...), authorization: Optional[str] = Header(None)):
    if not authorization:
        raise HTTPException(status_code=401, detail='Missing token')
    uid = verify_jwt(authorization.replace('Bearer ','').strip())
    content = await file.read()
    try:
        text = content.decode('utf-8', errors='ignore')
    except:
        text = str(content)
    eid = add_to_kb(text, metadata={'u':uid, 'filename': getattr(file,'filename',None)})
    return {'status':'ok','id':eid}

@app.post('/chat')
def chat(model: ChatModel, authorization: Optional[str] = Header(None)):
    user_id = None
    if authorization:
        try:
            user_id = verify_jwt(authorization.replace('Bearer ','').strip())
        except:
            pass
    retrieved_docs = semantic_search(model.text, topk=3)
    retrieved_text = '\n'.join([d['text'] for d in retrieved_docs]) if retrieved_docs else ''
    system_prompt = PERSONALITY_PROMPTS.get(model.personality, PERSONALITY_PROMPTS['friendly']) + '\nUse the KB texts below if relevant:\n' + retrieved_text
    messages = [{'role':'system','content':system_prompt}, {'role':'user','content':model.text}]
    try:
        resp = openai.ChatCompletion.create(model=os.getenv('OPENAI_MODEL','gpt-4o-mini') if os.getenv('USE_GPT4')=='1' else os.getenv('OPENAI_MODEL','gpt-3.5-turbo'),
                                            messages=messages, temperature=float(os.getenv('TEMPERATURE','0.6')), max_tokens=600)
        assistant_text = resp['choices'][0]['message']['content'].strip()
        usage = resp.get('usage',{})
        tokens_used = usage.get('total_tokens',0)
        cost = tokens_used * 0.000002
        if user_id:
            add_usage(user_id, tokens_used, cost)
        return {'reply': assistant_text, 'usage': usage, 'retrieved': [d.get('id') for d in retrieved_docs]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post('/transcribe')
async def transcribe(audio: UploadFile = File(...), authorization: Optional[str] = Header(None)):
    if not authorization:
        raise HTTPException(status_code=401, detail='Missing token')
    uid = verify_jwt(authorization.replace('Bearer ','').strip())
    data = await audio.read()
    tmp = f'/tmp/{uuid.uuid4()}.bin'
    with open(tmp,'wb') as f:
        f.write(data)
    try:
        audio_file = open(tmp, 'rb')
        resp = openai.Audio.transcribe('whisper-1', audio_file)
        text = resp.get('text','')
        return {'text': text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get('/tts')
def tts(text: str, lang: str = 'en', authorization: Optional[str] = Header(None)):
    try:
        if authorization:
            verify_jwt(authorization.replace('Bearer ','').strip())
    except:
        pass
    from gtts import gTTS
    tts = gTTS(text=text, lang=lang)
    fname = f'/tmp/{uuid.uuid4()}.mp3'
    tts.save(fname)
    return {'audio_path': fname}
