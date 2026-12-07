import json
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET
from django.views.decorators.csrf import csrf_exempt

from .models import ChatSession, UploadedDocument, Message
from . import rag_engine


# ── Helper ─────────────────────────────────────────────────────────────────────
def _get_groq_key(request, session_obj=None):
    """Fetch API key from Django session (never stored in DB)."""
    return request.session.get("groq_api_key", "")


# ── Index — session list ───────────────────────────────────────────────────────
def index(request):
    sessions = ChatSession.objects.all()
    groq_key = request.session.get("groq_api_key", "")
    return render(request, "chat/index.html", {
        "sessions": sessions,
        "groq_key": groq_key,
    })


# ── Save API key ───────────────────────────────────────────────────────────────
@require_POST
def save_api_key(request):
    data = json.loads(request.body)
    key  = data.get("key", "").strip()
    request.session["groq_api_key"] = key
    return JsonResponse({"ok": True})


# ── Create new session ─────────────────────────────────────────────────────────
@require_POST
def create_session(request):
    data = json.loads(request.body)
    name = data.get("name", "New Session").strip() or "New Session"
    session = ChatSession.objects.create(name=name, groq_key="")
    return JsonResponse({"id": str(session.id), "name": session.name})


# ── Rename session ─────────────────────────────────────────────────────────────
@require_POST
def rename_session(request, session_id):
    data    = json.loads(request.body)
    name    = data.get("name", "").strip()
    session = get_object_or_404(ChatSession, id=session_id)
    if name:
        session.name = name
        session.save()
    return JsonResponse({"ok": True, "name": session.name})


# ── Delete session ─────────────────────────────────────────────────────────────
@require_POST
def delete_session(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id)
    session.delete()
    return JsonResponse({"ok": True})


# ── Chat view ──────────────────────────────────────────────────────────────────
def chat_view(request, session_id):
    session   = get_object_or_404(ChatSession, id=session_id)
    messages  = session.messages.all()
    documents = session.documents.all()
    groq_key  = _get_groq_key(request)
    chain_ready = rag_engine.get_chain(str(session_id)) is not None

    return render(request, "chat/chat.html", {
        "session":     session,
        "messages":    messages,
        "documents":   documents,
        "groq_key":    groq_key,
        "chain_ready": chain_ready,
    })


# ── Upload PDFs ────────────────────────────────────────────────────────────────
@require_POST
def upload_pdfs(request, session_id):
    session  = get_object_or_404(ChatSession, id=session_id)
    groq_key = _get_groq_key(request)

    if not groq_key:
        return JsonResponse({"error": "No API key set."}, status=400)

    files = request.FILES.getlist("pdfs")
    if not files:
        return JsonResponse({"error": "No files uploaded."}, status=400)

    # Save files to DB + disk
    saved = []
    for f in files:
        doc = UploadedDocument.objects.create(
            session=session,
            file=f,
            original_name=f.name,
        )
        saved.append(doc)

    # Build RAG chain over ALL session documents
    all_docs = session.documents.all()
    pdf_paths = [doc.file.path for doc in all_docs]

    try:
        _, chunk_count = rag_engine.build_rag_chain(str(session_id), groq_key, pdf_paths)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

    # Update chunk counts
    for doc in saved:
        doc.chunk_count = chunk_count // len(all_docs)
        doc.save()

    return JsonResponse({
        "ok": True,
        "chunk_count": chunk_count,
        "docs": [{"id": d.id, "name": d.original_name} for d in saved],
    })


# ── Send message ───────────────────────────────────────────────────────────────
@require_POST
def send_message(request, session_id):
    session  = get_object_or_404(ChatSession, id=session_id)
    data     = json.loads(request.body)
    question = data.get("question", "").strip()

    if not question:
        return JsonResponse({"error": "Empty question."}, status=400)

    chain = rag_engine.get_chain(str(session_id))
    if chain is None:
        return JsonResponse({"error": "Documents not processed yet."}, status=400)

    # Save user message
    Message.objects.create(session=session, role="user", content=question)

    # Get answer
    try:
        answer = rag_engine.ask(str(session_id), str(session_id), question)
    except Exception as e:
        err = str(e)
        if "invalid_api_key" in err or "401" in err:
            answer = "❌ Invalid API key. Please update it in the sidebar."
        elif "rate_limit" in err.lower():
            answer = "⚠️ Rate limit reached. Please wait a moment."
        else:
            answer = f"⚠️ Error: {err[:300]}"

    # Save assistant message
    Message.objects.create(session=session, role="assistant", content=answer)
    session.save()  # bumps updated_at

    return JsonResponse({"answer": answer})


# ── Clear chat messages ────────────────────────────────────────────────────────
@require_POST
def clear_chat(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id)
    session.messages.all().delete()
    # Also clear in-memory history
    from . import rag_engine as re
    if str(session_id) in re._msg_stores:
        re._msg_stores[str(session_id)] = {}
    return JsonResponse({"ok": True})


# ── Delete a document from session ────────────────────────────────────────────
@require_POST
def delete_document(request, session_id, doc_id):
    session = get_object_or_404(ChatSession, id=session_id)
    doc     = get_object_or_404(UploadedDocument, id=doc_id, session=session)
    doc.file.delete(save=False)
    doc.delete()

    # Rebuild chain if documents remain
    remaining = session.documents.all()
    if remaining:
        groq_key = _get_groq_key(request)
        if groq_key:
            pdf_paths = [d.file.path for d in remaining]
            rag_engine.build_rag_chain(str(session_id), groq_key, pdf_paths)
    else:
        rag_engine._rag_chains.pop(str(session_id), None)

    return JsonResponse({"ok": True})
