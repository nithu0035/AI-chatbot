# Demo Script
1. Start backend: cd backend && pip install -r requirements.txt && uvicorn app:app --reload --port 8000
2. Start frontend: cd frontend-react && npm install && npm start
3. Register a user on frontend, login to obtain token
4. Upload a small KB file (company_notes.txt) and ask a question referencing it
5. Ask the same question across personalities and record responses
6. Upload an audio clip to transcribe and show the transcript appears as a user message
7. Use TTS button to generate mp3 and play it
8. Save transcripts via backend endpoint if desired
