"""
utils/vector_store.py — ChromaDB Vector Store
==============================================
Manages all interactions with ChromaDB:
  - Initialising the collection
  - Adding document chunks
  - Semantic similarity search
  - Deleting documents
  - Statistics
"""

import logging
import uuid
from typing import List, Dict, Any, Optional

import chromadb
from sentence_transformers import SentenceTransformer

from config import CHROMA_CONFIG

logger = logging.getLogger(__name__)


class VectorStore:
    """Thin wrapper around ChromaDB + Sentence-Transformers embeddings."""

    def __init__(self):
        self.db_path = CHROMA_CONFIG["db_path"]
        self.collection_name = CHROMA_CONFIG["collection_name"]
        self.embedding_model_name = CHROMA_CONFIG["embedding_model"]
        self._client: Optional[chromadb.ClientAPI] = None
        self._collection = None
        self._embedder: Optional[SentenceTransformer] = None

    # ----------------------------------------------------------
    # Lazy initialisation
    # ----------------------------------------------------------

    def _get_client(self):
        if self._client is None:
            logger.info(f"Initialising ChromaDB at '{self.db_path}'")
            self._client = chromadb.PersistentClient(path=self.db_path)
        return self._client

    def _get_collection(self):
        if self._collection is None:
            client = self._get_client()
            self._collection = client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            logger.info(f"Collection '{self.collection_name}' ready.")
        return self._collection

    def _get_embedder(self) -> SentenceTransformer:
        if self._embedder is None:
            logger.info(f"Loading embedding model: {self.embedding_model_name}")
            self._embedder = SentenceTransformer(self.embedding_model_name)
        return self._embedder

    # ----------------------------------------------------------
    # Public API
    # ----------------------------------------------------------

    def add_documents(self, chunks: List[Dict[str, Any]]) -> int:
        """
        Embed and store a list of chunk dicts produced by PDFProcessor.

        Args:
            chunks: [{"text": str, "metadata": dict}, ...]

        Returns:
            Number of chunks added.
        """
        if not chunks:
            return 0

        collection = self._get_collection()
        embedder = self._get_embedder()

        texts = [c["text"] for c in chunks]
        metadatas = [c["metadata"] for c in chunks]
        ids = [str(uuid.uuid4()) for _ in chunks]

        logger.info(f"Embedding {len(texts)} chunks …")
        embeddings = embedder.encode(texts, show_progress_bar=False).tolist()

        # ChromaDB accepts batches — split into 500 to stay safe
        batch_size = 500
        for i in range(0, len(texts), batch_size):
            collection.add(
                ids=ids[i: i + batch_size],
                embeddings=embeddings[i: i + batch_size],
                documents=texts[i: i + batch_size],
                metadatas=metadatas[i: i + batch_size],
            )

        logger.info(f"Added {len(texts)} chunks to collection.")
        return len(texts)

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """
        Retrieve the top-k most relevant chunks for a query.

        Args:
            query: User's natural-language question.
            top_k: Number of chunks to return.

        Returns:
            List of dicts: [{text, metadata, distance}, ...]
        """
        collection = self._get_collection()
        embedder = self._get_embedder()

        query_embedding = embedder.encode([query], show_progress_bar=False).tolist()
        n_results = min(top_k, collection.count())

        if n_results == 0:
            logger.warning("Collection is empty — no results.")
            return []

        results = collection.query(
            query_embeddings=query_embedding,
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

        output = []
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]

        for doc, meta, dist in zip(docs, metas, dists):
            output.append({
                "text": doc,
                "metadata": meta,
                "distance": round(dist, 4),
            })

        return output

    def delete_document(self, filename: str) -> int:
        """
        Delete all chunks whose 'source' metadata matches filename.

        Returns:
            Number of chunks deleted.
        """
        collection = self._get_collection()
        results = collection.get(where={"source": filename})
        ids = results.get("ids", [])
        if ids:
            collection.delete(ids=ids)
            logger.info(f"Deleted {len(ids)} chunks for '{filename}'")
        return len(ids)

    def list_documents(self) -> List[Dict[str, Any]]:
        """
        Return a de-duplicated list of documents stored in the collection.

        Returns:
            List of dicts: [{filename, category, total_chunks, pages}, ...]
        """
        collection = self._get_collection()
        all_meta = collection.get(include=["metadatas"])["metadatas"]

        seen: Dict[str, Dict[str, Any]] = {}
        for meta in all_meta:
            src = meta.get("source", "unknown")
            if src not in seen:
                seen[src] = {
                    "filename": src,
                    "category": meta.get("category", "Other"),
                    "total_chunks": meta.get("total_chunks", 0),
                    "pages": meta.get("pages", "—"),
                    "uploaded_at": meta.get("uploaded_at", "—"),
                }
        return list(seen.values())

    def get_stats(self) -> Dict[str, Any]:
        """Return collection statistics."""
        collection = self._get_collection()
        total_chunks = collection.count()
        docs = self.list_documents()
        return {
            "total_chunks": total_chunks,
            "total_documents": len(docs),
            "collection_name": self.collection_name,
        }

    def reset_collection(self) -> bool:
        """Drop and recreate the collection (full rebuild)."""
        try:
            client = self._get_client()
            client.delete_collection(self.collection_name)
            self._collection = None          # force re-create on next access
            self._get_collection()           # recreate
            logger.info("Collection reset successfully.")
            return True
        except Exception as exc:
            logger.error(f"Failed to reset collection: {exc}")
            return False
