# Backend README
Requirements:
- Python 3.11
- OPENAI_API_KEY
- (Optional) Install chromadb to enable persistent vector DB

Quickstart:
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload --port 8000

To enable ChromaDB:
pip install chromadb
(Chroma may require additional system deps)
