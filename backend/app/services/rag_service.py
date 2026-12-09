"""ChromaDB knowledge ingestion and retrieval service for EduPulse."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import re
from typing import Any

import chromadb
from chromadb.api.models.Collection import Collection
from chromadb.utils import embedding_functions

from app.core.config import settings
from app.schemas.diagnosis import RagSourceItem

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_KNOWLEDGE_DIR = BACKEND_DIR / "data" / "knowledge"
COLLECTION_DEFAULT_NAME = "edupulse_knowledge_default"
COLLECTION_OPENAI_NAME = "edupulse_knowledge_openai"


def resolve_chroma_dir(persist_dir: str | None = None) -> Path:
    """Resolve ChromaDB persistence directory relative to backend root."""
    raw = persist_dir or settings.CHROMA_PERSIST_DIR
    path = Path(raw)
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()


def normalize_subject(subject: str | None) -> str | None:
    """Normalize user-supplied subject label (e.g. '初中数学' -> '数学')."""
    if not subject:
        return None
    cleaned = subject.strip()
    if "数学" in cleaned:
        return "数学"
    if "物理" in cleaned:
        return "物理"
    return cleaned or None


@dataclass(frozen=True)
class KnowledgeChunk:
    """Single parsed chunk extracted from a K12 knowledge Markdown document."""

    chunk_id: str
    doc_id: str
    title: str
    subject: str
    grade: str
    section: str
    content: str


class OpenAICompatibleEmbeddingFunction:
    """Chroma-compatible embedding function backed by OpenAI-compatible Embeddings API."""

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key, base_url=base_url)
        self._model = model

    def __call__(self, input: list[str]) -> list[list[float]]:  # noqa: A002
        response = self._client.embeddings.create(model=self._model, input=input)
        return [item.embedding for item in response.data]


def _extract_metadata(text: str, fallback_stem: str) -> dict[str, str]:
    """Parse title and bullet metadata fields from a knowledge Markdown file."""
    title = fallback_stem
    title_match = re.search(r"^#\s+(.+)$", text, flags=re.MULTILINE)
    if title_match:
        title = title_match.group(1).strip()

    def _field(name: str, default: str = "") -> str:
        pattern = rf"^-\s*\*\*{re.escape(name)}\*\*:\s*`?([^`\r\n]+)`?"
        match = re.search(pattern, text, flags=re.MULTILINE)
        return match.group(1).strip() if match else default

    doc_id = _field("doc_id", fallback_stem)
    subject = normalize_subject(_field("学科", "")) or (
        "数学" if fallback_stem.startswith("math") else "物理" if fallback_stem.startswith("physics") else "通用"
    )
    grade = _field("年级", "初中")
    chapter = _field("课标章节", "")
    core_points = _field("核心考点", "")

    return {
        "doc_id": doc_id,
        "title": title,
        "subject": subject,
        "grade": grade,
        "chapter": chapter,
        "core_points": core_points,
    }


def chunk_markdown_document(file_path: Path) -> list[KnowledgeChunk]:
    """Split a Markdown knowledge document into section-level semantic chunks."""
    raw_text = file_path.read_text(encoding="utf-8").strip()
    if not raw_text:
        return []

    meta = _extract_metadata(raw_text, file_path.stem)
    parts = re.split(r"(?=^##\s+)", raw_text, flags=re.MULTILINE)

    chunks: list[KnowledgeChunk] = []
    header_prefix = (
        f"【{meta['title']} | 学科：{meta['subject']} | 年级：{meta['grade']}"
        + (f" | 课标：{meta['chapter']}" if meta["chapter"] else "")
        + "】"
    )

    section_parts = [p.strip() for p in parts if p.strip().startswith("## ")]
    if not section_parts:
        chunks.append(
            KnowledgeChunk(
                chunk_id=f"{meta['doc_id']}#0",
                doc_id=meta["doc_id"],
                title=meta["title"],
                subject=meta["subject"],
                grade=meta["grade"],
                section="全文",
                content=f"{header_prefix}\n{raw_text}",
            )
        )
        return chunks

    for idx, sec_text in enumerate(section_parts):
        sec_heading_match = re.match(r"^##\s+(.+)$", sec_text, flags=re.MULTILINE)
        sec_name = sec_heading_match.group(1).strip() if sec_heading_match else f"片段{idx + 1}"
        # Keep core keywords from metadata in each chunk so semantic & lexical matching both benefit.
        enriched = (
            f"{header_prefix}\n"
            + (f"核心考点：{meta['core_points']}\n" if meta["core_points"] else "")
            + sec_text
        )
        chunks.append(
            KnowledgeChunk(
                chunk_id=f"{meta['doc_id']}#{idx}",
                doc_id=meta["doc_id"],
                title=meta["title"],
                subject=meta["subject"],
                grade=meta["grade"],
                section=sec_name,
                content=enriched,
            )
        )

    return chunks


def _chinese_lexical_score(query: str, target: str) -> float:
    """Compute lightweight character/bigram overlap score in [0, 1] for CJK queries."""
    q_clean = re.sub(r"[\s\d\W_]+", "", query.lower())
    t_clean = re.sub(r"[\s\d\W_]+", "", target.lower())
    if not q_clean or not t_clean:
        return 0.0

    q_bigrams = {q_clean[i : i + 2] for i in range(max(len(q_clean) - 1, 1))}
    t_bigrams = {t_clean[i : i + 2] for i in range(max(len(t_clean) - 1, 1))}
    bigram_hits = len(q_bigrams & t_bigrams) / max(len(q_bigrams), 1)

    q_chars = set(q_clean)
    t_chars = set(t_clean)
    char_hits = len(q_chars & t_chars) / max(len(q_chars), 1)

    return min(1.0, 0.7 * bigram_hits + 0.3 * char_hits)


class RagService:
    """Manages local K12 knowledge ingestion into ChromaDB and Top-K retrieval.

    Embedding backend selection:
    - If `EMBEDDING_MODEL` is set and `LLM_API_KEY` is configured (non-placeholder),
      uses the OpenAI-compatible Embeddings API on a dedicated collection.
    - Otherwise, uses ChromaDB's built-in local ONNX `DefaultEmbeddingFunction`
      (`all-MiniLM-L6-v2`) combined with lightweight CJK lexical reranking.
    """

    def __init__(
        self,
        persist_dir: Path | None = None,
        knowledge_dir: Path | None = None,
    ) -> None:
        self.persist_dir = persist_dir or resolve_chroma_dir()
        self.knowledge_dir = knowledge_dir or DEFAULT_KNOWLEDGE_DIR
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        self.embedding_backend = "chroma_default"
        self._collection = self._init_collection()

    def _has_valid_embedding_api(self) -> bool:
        api_key = (settings.LLM_API_KEY or "").strip()
        model = (settings.EMBEDDING_MODEL or "").strip()
        return bool(model and api_key and api_key != "your_api_key_here")

    def _init_collection(self) -> Collection:
        if self._has_valid_embedding_api():
            try:
                ef = OpenAICompatibleEmbeddingFunction(
                    api_key=settings.LLM_API_KEY,
                    base_url=settings.LLM_BASE_URL,
                    model=settings.EMBEDDING_MODEL,
                )
                # Probe once so incompatible endpoints (e.g. DeepSeek chat-only key) fall back cleanly.
                ef(["课标考点检索初始化检测"])
                self.embedding_backend = f"openai_api:{settings.EMBEDDING_MODEL}"
                return self._client.get_or_create_collection(
                    name=COLLECTION_OPENAI_NAME,
                    embedding_function=ef,
                    metadata={"hnsw:space": "cosine"},
                )
            except Exception as exc:  # pragma: no cover - external API fallback
                logger.warning(
                    "Embedding API (%s) unavailable, falling back to Chroma default embedding: %s",
                    settings.EMBEDDING_MODEL,
                    exc,
                )

        default_ef = embedding_functions.DefaultEmbeddingFunction()
        self.embedding_backend = "chroma_default"
        return self._client.get_or_create_collection(
            name=COLLECTION_DEFAULT_NAME,
            embedding_function=default_ef,
            metadata={"hnsw:space": "cosine"},
        )

    def count(self) -> int:
        """Return total number of indexed chunks in the active ChromaDB collection."""
        return self._collection.count()

    def ingest_knowledge(self, force_reindex: bool = False) -> dict[str, Any]:
        """Scan `knowledge/*.md`, chunk, and ingest missing chunks into ChromaDB."""
        if not self.knowledge_dir.exists():
            logger.warning("Knowledge directory does not exist: %s", self.knowledge_dir)
            return {"status": "empty", "added": 0, "skipped": 0, "total": self.count()}

        md_files = sorted(self.knowledge_dir.glob("*.md"))
        all_chunks: list[KnowledgeChunk] = []
        for md_file in md_files:
            all_chunks.extend(chunk_markdown_document(md_file))

        if not all_chunks:
            return {"status": "empty", "added": 0, "skipped": 0, "total": self.count()}

        if force_reindex:
            existing_ids: set[str] = set()
            current = self._collection.get(include=[])
            if current and current.get("ids"):
                self._collection.delete(ids=current["ids"])
        else:
            existing = self._collection.get(include=[])
            existing_ids = set(existing.get("ids") or [])

        new_chunks = [c for c in all_chunks if c.chunk_id not in existing_ids]
        if not new_chunks:
            logger.info(
                "ChromaDB collection '%s' already contains all %d knowledge chunks; skipping duplicate ingestion.",
                self._collection.name,
                len(all_chunks),
            )
            return {
                "status": "skipped",
                "added": 0,
                "skipped": len(all_chunks),
                "total": self.count(),
                "embedding_backend": self.embedding_backend,
            }

        batch_size = 50
        for start in range(0, len(new_chunks), batch_size):
            batch = new_chunks[start : start + batch_size]
            self._collection.add(
                ids=[c.chunk_id for c in batch],
                documents=[c.content for c in batch],
                metadatas=[
                    {
                        "doc_id": c.doc_id,
                        "title": c.title,
                        "subject": c.subject,
                        "grade": c.grade,
                        "section": c.section,
                    }
                    for c in batch
                ],
            )

        logger.info(
            "Ingested %d new knowledge chunks into ChromaDB '%s' (%s).",
            len(new_chunks),
            self._collection.name,
            self.embedding_backend,
        )
        return {
            "status": "ingested",
            "added": len(new_chunks),
            "skipped": len(all_chunks) - len(new_chunks),
            "total": self.count(),
            "embedding_backend": self.embedding_backend,
        }

    def retrieve(
        self,
        query: str,
        subject: str | None = None,
        top_k: int = 3,
    ) -> list[RagSourceItem]:
        """Retrieve Top-K distinct curriculum knowledge items matching subject and query text."""
        total = self.count()
        if total == 0 or not query.strip():
            return []

        norm_subject = normalize_subject(subject)
        where_filter = {"subject": norm_subject} if norm_subject in {"数学", "物理"} else None

        # Fetch a broader candidate set so we can deduplicate by doc_id and apply CJK reranking.
        n_candidates = min(total, max(top_k * 6, 15))
        if self.embedding_backend == "chroma_default":
            n_candidates = min(total, 60)

        try:
            raw = self._collection.query(
                query_texts=[query.strip()],
                n_results=n_candidates,
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )
        except Exception:
            # Fallback without filter if filtered subset is empty or smaller than n_results.
            raw = self._collection.query(
                query_texts=[query.strip()],
                n_results=min(total, n_candidates),
                include=["documents", "metadatas", "distances"],
            )

        ids_list = (raw.get("ids") or [[]])[0]
        docs_list = (raw.get("documents") or [[]])[0]
        metas_list = (raw.get("metadatas") or [[]])[0]
        dists_list = (raw.get("distances") or [[]])[0]

        best_by_doc: dict[str, RagSourceItem] = {}
        for idx, _chunk_id in enumerate(ids_list):
            doc_text = docs_list[idx] if idx < len(docs_list) else ""
            meta = metas_list[idx] if idx < len(metas_list) else {}
            dist = float(dists_list[idx]) if idx < len(dists_list) else 1.0

            # Cosine distance in ChromaDB is typically in [0, 2]; map cleanly to [0, 1].
            vec_score = max(0.0, min(1.0, 1.0 - dist / 2.0))
            if self.embedding_backend == "chroma_default":
                lex_score = _chinese_lexical_score(query, doc_text)
                final_score = round(min(1.0, 0.35 * vec_score + 0.65 * lex_score), 4)
            else:
                final_score = round(vec_score, 4)

            doc_id = str(meta.get("doc_id") or _chunk_id)
            title = str(meta.get("title") or doc_id)
            section = str(meta.get("section") or "")
            display_title = f"{title}（{section}）" if section and section != "全文" else title

            snippet = doc_text.strip()
            if len(snippet) > 420:
                snippet = snippet[:417].rstrip() + "..."

            candidate = RagSourceItem(
                doc_id=doc_id,
                title=display_title,
                content=snippet,
                score=final_score,
            )
            prev = best_by_doc.get(doc_id)
            if prev is None or candidate.score > prev.score:
                best_by_doc[doc_id] = candidate

        ranked = sorted(best_by_doc.values(), key=lambda item: item.score, reverse=True)
        return ranked[:top_k]


_rag_service: RagService | None = None


def get_rag_service() -> RagService:
    """Return process-wide singleton RagService instance."""
    global _rag_service
    if _rag_service is None:
        _rag_service = RagService()
    return _rag_service
