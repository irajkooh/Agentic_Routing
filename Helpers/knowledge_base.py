"""File-grounded retrieval over Data/ and Docs/ with a reusable Chroma index."""
from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = (ROOT / "Data", ROOT / "Docs")
CHROMA_DIR = ROOT / "Docs" / "chroma_vector_store"
MANIFEST_PATH = CHROMA_DIR / "source_manifest.json"
COLLECTION_NAME = "agentic_routing_project_knowledge"
SUPPORTED_SUFFIXES = {".csv", ".json", ".md", ".txt", ".yaml", ".yml", ".toml", ".mmd", ".html", ".svg", ".pdf"}
_LOCK = threading.RLock()
_INDEXED_FINGERPRINT: str | None = None


def _source_files() -> list[Path]:
    supported = {
        path for folder in SOURCE_DIRS if folder.is_dir()
        for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
        and CHROMA_DIR not in path.parents
    }
    # Documentation PDFs are first-class RAG sources. Include every one in Docs,
    # including underscore-prefixed titles, regardless of the generic file list.
    docs_dir = ROOT / "Docs"
    docs_pdfs = {
        path for path in docs_dir.rglob("*")
        if docs_dir.is_dir() and path.is_file() and path.suffix.lower() == ".pdf"
        and CHROMA_DIR not in path.parents
    }
    return sorted(supported | docs_pdfs)


def _source_fingerprint(files: list[Path] | None = None) -> str:
    """Hash current source bytes without extracting PDF text or rebuilding vectors."""
    parts = []
    for path in files if files is not None else _source_files():
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            continue
        parts.append(path.relative_to(ROOT).as_posix() + ":" + digest)
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _read_manifest() -> dict | None:
    try:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return manifest if isinstance(manifest, dict) else None


def _write_manifest(fingerprint: str, document_count: int) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = MANIFEST_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps({
        "source_fingerprint": fingerprint,
        "document_count": document_count,
    }, indent=2) + "\n", encoding="utf-8")
    temporary.replace(MANIFEST_PATH)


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


def _load_documents(files: list[Path] | None = None) -> tuple[str, list[str], list[dict[str, str | int]]]:
    files = files if files is not None else _source_files()
    fingerprint = _source_fingerprint(files)
    documents: list[str] = []
    metadatas: list[dict[str, str | int]] = []
    for path in files:
        relative = path.relative_to(ROOT).as_posix()
        try:
            source_pages = _extract_text(path)
        except Exception:
            # Ignore unreadable files and continue indexing the remaining sources.
            continue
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
    """Reuse persisted vectors when source hashes match; re-index only on change."""
    question = str(question or "").strip()
    if not question:
        return []
    with _LOCK:
        files = _source_files()
        fingerprint = _source_fingerprint(files)
        client, collection = _client_collection()
        try:
            manifest = _read_manifest()
            count = collection.count()
            if not (manifest
                    and manifest.get("source_fingerprint") == fingerprint
                    and manifest.get("document_count") == count):
                fingerprint, documents, metadatas = _load_documents(files)
                _refresh(collection, fingerprint, documents, metadatas)
                count = collection.count()
                _write_manifest(fingerprint, count)
            if not count:
                return []
            result = collection.query(query_texts=[question], n_results=min(limit, count))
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
