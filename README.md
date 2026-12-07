# DocuChat — Django RAG PDF Chat App

## Quick Start

```bash
# 1. Create virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Mac/Linux

# 2. Install dependencies (numpy first!)
pip install numpy==2.1.3 --only-binary=:all:
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env and set DJANGO_SECRET_KEY

# 4. Run migrations
python manage.py migrate

# 5. Start server
python manage.py runserver
```

Open http://127.0.0.1:8000

## Usage
1. Enter your free Groq API key (console.groq.com) in the sidebar
2. Create a new session
3. Upload PDF files and click Index Documents
4. Sidebar auto-collapses — start chatting!

## Structure
docuchat/
  core/          Django project config
  chat/          Main app
    models.py    ChatSession, UploadedDocument, Message
    views.py     All views + API endpoints
    rag_engine.py  LangChain RAG logic
    urls.py
    templates/
      chat/
        base.html
        index.html   Session list / home
        chat.html    Chat interface
  media/pdfs/    Uploaded PDFs
  chroma_db/     Vector store (per session)
  db.sqlite3     SQLite database
