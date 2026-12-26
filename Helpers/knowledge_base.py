"""Fresh, file-grounded retrieval over the project's Data and Docs folders."""
from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = (ROOT / "Data", ROOT / "Docs")
CHROMA_DIR = ROOT / ".cache" / "knowledge_base" / "chroma"
COLLECTION_NAME = "agentic_routing_project_knowledge"
SUPPORTED_SUFFIXES = {".csv", ".json", ".md", ".txt", ".yaml", ".yml", ".toml", ".mmd", ".html", ".svg", ".pdf"}
_LOCK = threading.RLock()
_INDEXED_FINGERPRINT: str | None = None


def _source_files() -> list[Path]:
    supported = {
        path for folder in SOURCE_DIRS if folder.is_dir()
        for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
    }
    # Documentation PDFs are first-class RAG sources. Include every one in Docs,
    # including underscore-prefixed titles, regardless of the generic file list.
    docs_dir = ROOT / "Docs"
    docs_pdfs = {
        path for path in docs_dir.rglob("*")
        if docs_dir.is_dir() and path.is_file() and path.suffix.lower() == ".pdf"
    }
    return sorted(supported | docs_pdfs)


def _extract_text(path: Path) -> list[tuple[str, int | None]]:
    """Return text and optional page number, keeping parsers deliberately small."""
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        result = []
        for page_number, page in enumerate(PdfReader(str(path)).pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                result.append((text, page_number))
        return result
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".json":
        try:
            raw = json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
        except json.JSONDecodeError:
            pass
    elif path.suffix.lower() in {".html", ".svg"}:
        raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
        raw = re.sub(r"(?s)<[^>]+>", " ", raw)
        raw = re.sub(r"&nbsp;|&#160;", " ", raw)
    return [(raw, None)]


def _chunks(text: str, size: int = 1200, overlap: int = 180) -> list[str]:
    normalized = re.sub(r"\r\n?", "\n", text).strip()
    if not normalized:
        return []
    chunks = []
    start = 0
    while start < len(normalized):
        end = min(start + size, len(normalized))
        if end < len(normalized):
            boundary = max(normalized.rfind("\n", start, end), normalized.rfind(". ", start, end))
            if boundary > start + size // 2:
                end = boundary + 1
        chunk = normalized[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(normalized):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _load_documents() -> tuple[str, list[str], list[dict[str, str | int]]]:
    files = _source_files()
    fingerprint_parts = []
    documents: list[str] = []
    metadatas: list[dict[str, str | int]] = []
    for path in files:
        relative = path.relative_to(ROOT).as_posix()
        try:
            content = path.read_bytes()
            source_pages = _extract_text(path)
        except Exception:
            # Ignore unreadable files and continue indexing the remaining sources.
            continue
        fingerprint_parts.append(relative + ":" + hashlib.sha256(content).hexdigest())
        pieces = []
        for page_text, page_number in source_pages:
            for chunk in _chunks(page_text):
                pieces.append((chunk, page_number))
        total = len(pieces)
        for index, (chunk, page_number) in enumerate(pieces, start=1):
            meta: dict[str, str | int] = {"source": relative, "chunk": index, "chunks": total}
            if page_number is not None:
                meta["page"] = page_number
            documents.append(chunk)
            metadatas.append(meta)
    fingerprint = hashlib.sha256("\n".join(fingerprint_parts).encode("utf-8")).hexdigest()
    return fingerprint, documents, metadatas


def _client_collection():
    import chromadb

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return client, client.get_or_create_collection(COLLECTION_NAME, metadata={"hnsw:space": "cosine"})


def _refresh(collection, fingerprint: str, documents: list[str], metadatas: list[dict[str, str | int]]) -> None:
    global _INDEXED_FINGERPRINT
    if _INDEXED_FINGERPRINT == fingerprint and collection.count() == len(documents):
        return
    ids = collection.get(include=[]).get("ids", [])
    if ids:
        collection.delete(ids=ids)
    if documents:
        collection.upsert(
            ids=[hashlib.sha256(f"{fingerprint}:{i}".encode()).hexdigest() for i in range(len(documents))],
            documents=documents,
            metadatas=metadatas,
        )
    _INDEXED_FINGERPRINT = fingerprint


def retrieve_knowledge(question: str, limit: int = 6) -> list[dict[str, str | float | int]]:
    """Refresh changed sources, then return the closest project passages."""
    question = str(question or "").strip()
    if not question:
        return []
    with _LOCK:
        fingerprint, documents, metadatas = _load_documents()
        client, collection = _client_collection()
        try:
            _refresh(collection, fingerprint, documents, metadatas)
            if not documents:
                return []
            result = collection.query(query_texts=[question], n_results=min(limit, len(documents)))
            found = []
            docs = (result.get("documents") or [[]])[0]
            metas = (result.get("metadatas") or [[]])[0]
            distances = (result.get("distances") or [[]])[0]
            for document, metadata, distance in zip(docs, metas, distances):
                item = {"text": document, "source": metadata["source"], "distance": float(distance)}
                if "page" in metadata:
                    item["page"] = int(metadata["page"])
                found.append(item)
            return found
        finally:
            # PersistentClient owns persistence; close is not required and is not
            # available on every supported Chroma client version.
            del client


def format_knowledge(passages: list[dict[str, str | float | int]]) -> str:
    if not passages:
        return "No readable passages were found in Data/ or Docs/."
    blocks = []
    for passage in passages:
        citation = str(passage["source"])
        if "page" in passage:
            citation += f", page {passage['page']}"
        blocks.append(f"SOURCE: {citation}\n{passage['text']}")
    return "\n\n---\n\n".join(blocks)
