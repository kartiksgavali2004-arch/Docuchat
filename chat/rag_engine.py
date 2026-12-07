"""
RAG engine — builds and caches a conversational RAG chain per session.
Each session gets its own Chroma collection so documents are isolated.
"""
import os, tempfile
from pathlib import Path

from langchain.chains import create_history_aware_retriever, create_retrieval_chain
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain_chroma import Chroma
from langchain_community.chat_message_histories import ChatMessageHistory
from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_groq import ChatGroq
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import PyPDFLoader

from django.conf import settings

# ── Module-level caches ────────────────────────────────────────────────────────
_embeddings  = None
_rag_chains  = {}          # session_id  -> RunnableWithMessageHistory
_msg_stores  = {}          # session_id  -> {thread_id -> ChatMessageHistory}


def get_embeddings():
    global _embeddings
    if _embeddings is None:
        if settings.HF_TOKEN:
            os.environ["HF_TOKEN"] = settings.HF_TOKEN
        _embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
    return _embeddings


def build_rag_chain(session_id: str, groq_api_key: str, pdf_paths: list[str]) -> tuple:
    """
    Build (or rebuild) the RAG chain for a session.
    Returns (chain, chunk_count).
    """
    embeddings = get_embeddings()
    llm = ChatGroq(groq_api_key=groq_api_key, model_name="llama-3.3-70b-versatile")

    # Load all PDFs
    documents = []
    for path in pdf_paths:
        loader = PyPDFLoader(path)
        documents.extend(loader.load())

    # Split
    splitter = RecursiveCharacterTextSplitter(chunk_size=5000, chunk_overlap=500)
    splits   = splitter.split_documents(documents)

    # Vector store — separate collection per session
    chroma_path = Path(settings.CHROMA_DB_PATH) / str(session_id)
    chroma_path.mkdir(parents=True, exist_ok=True)
    vectorstore = Chroma.from_documents(
        documents=splits,
        embedding=embeddings,
        persist_directory=str(chroma_path),
        collection_name=f"session_{session_id}",
    )
    retriever = vectorstore.as_retriever(search_kwargs={"k": 4})

    # Prompts
    ctx_prompt = ChatPromptTemplate.from_messages([
        ("system",
         "Given a chat history and the latest user question, "
         "formulate a standalone question. Do NOT answer — "
         "just reformulate if needed, otherwise return as-is."),
        MessagesPlaceholder("chat_history"),
        ("human", "{input}"),
    ])
    history_retriever = create_history_aware_retriever(llm, retriever, ctx_prompt)

    qa_prompt = ChatPromptTemplate.from_messages([
        ("system",
         "You are a precise document assistant. "
         "Answer using only the retrieved context below. "
         "If the answer is not in the context, say so honestly. "
         "Be concise — three sentences maximum.\n\n{context}"),
        MessagesPlaceholder("chat_history"),
        ("human", "{input}"),
    ])
    qa_chain  = create_stuff_documents_chain(llm, qa_prompt)
    rag_chain = create_retrieval_chain(history_retriever, qa_chain)

    # Per-session message store
    if session_id not in _msg_stores:
        _msg_stores[session_id] = {}

    def get_session_history(thread_id: str) -> BaseChatMessageHistory:
        store = _msg_stores[session_id]
        if thread_id not in store:
            store[thread_id] = ChatMessageHistory()
        return store[thread_id]

    chain = RunnableWithMessageHistory(
        rag_chain,
        get_session_history,
        input_messages_key="input",
        history_messages_key="chat_history",
        output_messages_key="answer",
    )

    _rag_chains[session_id] = chain
    return chain, len(splits)


def get_chain(session_id: str):
    return _rag_chains.get(str(session_id))


def ask(session_id: str, thread_id: str, question: str) -> str:
    chain = get_chain(session_id)
    if chain is None:
        raise RuntimeError("RAG chain not initialised for this session.")
    response = chain.invoke(
        {"input": question},
        config={"configurable": {"session_id": thread_id}},
    )
    return response.get("answer", "I could not find an answer in the documents.")
