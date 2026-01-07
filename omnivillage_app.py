# ===========================
# OMNIVILLAGE — FINAL BACKEND
# DeepSeek RAG + MongoDB + Admin Auth + PDF/CSV Upload
# ===========================

import os, json, shutil
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from pymongo import MongoClient
from datetime import datetime, timedelta
from jose import jwt, JWTError
from passlib.hash import bcrypt
import numpy as np
import faiss
import requests
import PyPDF2
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
import joblib
from dotenv import load_dotenv
load_dotenv()

# ===========================
# ENV CONFIG
# ===========================
MONGO_URI = os.getenv("MONGO_URI")
JWT_SECRET = os.getenv("JWT_SECRET")
DEEPSEEK_API_KEY = os.getenv("OPENROUTER_API_KEY")  # using your key
EMBED_MODEL = os.getenv("EMBED_MODEL", "text-embedding-3-small")
CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")
PORT = int(os.getenv("PORT", 8001))

openrouter_headers = {
    "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
    "HTTP-Referer": "http://localhost",
    "X-Title": "OmniVillage"
}

# ===========================
# INIT
# ===========================
app = FastAPI(title="OmniVillage Backend — FINAL")
app.add_middleware(CORS_ORIGIN := CORSMiddleware(
    app,
    allow_origins=["*"],
    allow_headers=["*"],
    allow_methods=["*"]
))

client = MongoClient(MONGO_URI)
db = client["OmniVillage"]

admins = db["admins"]
resources = db["resources"]
raw_docs = db["raw_documents"]
chatlogs = db["chatlogs"]

os.makedirs("vector_store", exist_ok=True)
os.makedirs("uploads", exist_ok=True)
os.makedirs("ml_data", exist_ok=True)

INDEX_PATH = "vector_store/index.faiss"
META_PATH = "vector_store/meta.json"
MODEL_PATH = "model.joblib"
VECT_PATH = "vect.joblib"

security = HTTPBearer()

# ===========================
# JWT
# ===========================
def create_jwt(payload):
    payload["exp"] = datetime.utcnow() + timedelta(days=7)
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

def verify_token(token):
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except:
        return None

def current_admin(cred: HTTPAuthorizationCredentials = Depends(security)):
    data = verify_token(cred.credentials)
    if not data or "username" not in data:
        raise HTTPException(401, "Invalid token")
    user = admins.find_one({"username": data["username"]})
    if not user:
        raise HTTPException(401, "Invalid admin")
    return user

# ===========================
# FAISS
# ===========================
def load_index():
    if os.path.exists(INDEX_PATH):
        try:
            return faiss.read_index(INDEX_PATH)
        except:
            pass
    return faiss.IndexFlatL2(1536)

def save_index(idx):
    faiss.write_index(idx, INDEX_PATH)

def append_vector(emb, meta):
    idx = load_index()
    idx.add(np.array(emb).astype("float32").reshape(1, -1))
    save_index(idx)
    lst = []
    if os.path.exists(META_PATH):
        lst = json.load(open(META_PATH, "r", encoding="utf-8"))
    lst.append(meta)
    json.dump(lst, open(META_PATH, "w", encoding="utf-8"), indent=2)

# ===========================
# DEEPSEEK / OPENROUTER
# ===========================
def embed(text):
    url = "https://openrouter.ai/api/v1/embeddings"
    r = requests.post(url, json={"model": EMBED_MODEL, "input": text},
                      headers=openrouter_headers, timeout=30)
    return r.json()["data"][0]["embedding"]

def chat(messages):
    url = "https://openrouter.ai/api/v1/chat/completions"
    r = requests.post(url, json={"model": CHAT_MODEL, "messages": messages},
                      headers=openrouter_headers, timeout=30)
    return r.json()["choices"][0]["message"]["content"]

# ===========================
# PDF PARSE + CHUNK
# ===========================
def extract_pdf(path):
    text = ""
    try:
        reader = PyPDF2.PdfReader(path)
        for p in reader.pages:
            text += p.extract_text() or ""
    except:
        pass
    return text

def chunk(text):
    parts = []
    i = 0
    while i < len(text):
        parts.append(text[i:i+1000])
        i += 800
    return parts

# ===========================
# ML (CSV)
# ===========================
def train_model():
    rows = []
    for f in os.listdir("ml_data"):
        if f.endswith(".csv"):
            df = pd.read_csv("ml_data/" + f).fillna("")
            for _, r in df.iterrows():
                rows.append(" | ".join(f"{k}:{v}" for k,v in r.items()))
    if not rows:
        return
    vect = TfidfVectorizer(max_features=15000)
    X = vect.fit_transform(rows)
    labels = ["data"] * len(rows)
    clf = LogisticRegression(max_iter=500).fit(X, labels)
    joblib.dump(clf, MODEL_PATH)
    joblib.dump(vect, VECT_PATH)

# ===========================
# SCHEMAS
# ===========================
class SignupIn(BaseModel): username: str; password: str
class LoginIn(BaseModel): username: str; password: str
class ChatIn(BaseModel): message: str

# ===========================
# ADMIN AUTH
# ===========================
@app.post("/admin/signup")
def signup(data: SignupIn):
    if admins.find_one({"username": data.username}):
        raise HTTPException(400,"Admin exists")
    admins.insert_one({
        "username": data.username,
        "password": bcrypt.hash(data.password),
        "createdAt": datetime.utcnow()
    })
    return {"ok": True}

@app.post("/admin/login")
def login(data: LoginIn):
    user = admins.find_one({"username": data.username})
    if not user or not bcrypt.verify(data.password, user["password"]):
        raise HTTPException(401,"Invalid credentials")
    return {"token": create_jwt({"username": user["username"]})}

# ===========================
# UPLOAD PDF
# ===========================
@app.post("/admin/upload-pdf")
def upload_pdf(file: UploadFile = File(...), admin=Depends(current_admin)):
    fname = f"{int(datetime.utcnow().timestamp())}_{file.filename}"
    path = f"uploads/{fname}"
    with open(path,"wb") as f: shutil.copyfileobj(file.file, f)

    text = extract_pdf(path)
    parts = chunk(text)
    
    for p in parts:
        emb = embed(p)
        append_vector(emb, {
            "type": "pdf",
            "file": fname,
            "snippet": p[:300],
            "createdAt": str(datetime.utcnow())
        })
    resources.insert_one({
        "type":"pdf",
        "file":fname,
        "chunks":len(parts),
        "uploadedAt":datetime.utcnow()
    })
    return {"ok":True, "chunks":len(parts)}

# ===========================
# UPLOAD CSV
# ===========================
@app.post("/admin/upload-csv")
def upload_csv(file: UploadFile = File(...), admin=Depends(current_admin)):
    if not file.filename.endswith(".csv"):
        raise HTTPException(400,"CSV only")
    fname = f"{int(datetime.utcnow().timestamp())}_{file.filename}"
    with open(f"ml_data/{fname}","wb") as f: shutil.copyfileobj(file.file,f)
    train_model()
    return {"ok":True}

# ===========================
# LIST + DELETE FILES
# ===========================
@app.get("/admin/list")
def list_files(admin=Depends(current_admin)):
    return {"resources": list(resources.find({},{"_id":0}))}

@app.delete("/admin/delete/{file}")
def delete(file:str, admin=Depends(current_admin)):
    resources.delete_many({"file":file})
    return {"ok":True}

# ===========================
# REINDEX RAW DOCUMENTS
# ===========================
@app.post("/admin/reindex-existing")
def reindex(admin=Depends(current_admin)):
    docs = list(raw_docs.find())
    c=0
    for d in docs:
        txt = d.get("text","")
        parts = chunk(txt)
        for p in parts:
            emb = embed(p)
            append_vector(emb,{
                "type":"existing",
                "file":d.get("filename","raw"),
                "snippet":p[:300]
            })
            c+=1
    return {"indexed":c}

# ===========================
# CHAT ENDPOINT
# ===========================
@app.post("/chat")
def chat_api(data: ChatIn):
    q = data.message
    q_emb = embed(q)

    idx = load_index()
    if idx.ntotal == 0:
        return {"reply":"No data indexed"}

    D, I = idx.search(np.array(q_emb).astype("float32").reshape(1,-1), 4)
    metas = json.load(open(META_PATH,"r",encoding="utf-8"))

    ctx = "\n\n".join([metas[i]["snippet"] for i in I[0] if i<len(metas)])

    msgs = [
        {"role":"system","content":f"Use ONLY this context:\n{ctx}"},
        {"role":"user","content":q}
    ]

    ans = chat(msgs)
    return {"reply": ans, "sources":[metas[i] for i in I[0] if i<len(metas)]}

# ===========================
# STATUS
# ===========================
@app.get("/status")
def status():
    idx = load_index()
    return {"ok":True, "vectors": idx.ntotal}

# ===========================
# RUN
# ===========================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("omnivillage_app:app", host="127.0.0.1", port=PORT)
