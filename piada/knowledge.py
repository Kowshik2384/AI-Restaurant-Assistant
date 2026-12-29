"""Semantic search over the restaurant's PDF documents."""

import re
import uuid
from collections.abc import Callable
from pathlib import Path

import chromadb
from chromadb.config import Settings
from pypdf import PdfReader

RUNNING_HEADER = "Piadineria Hygiene & Food Safety Compliance Report"  # on every page of both PDFs


def split_passages(page: str) -> list[str]:
    """Split a page into overlapping three-sentence passages, each led by the page title."""
    lines = [line.strip() for line in page.splitlines()]
    lines = [
        line for line in lines if line != RUNNING_HEADER and not re.fullmatch(r"Page \d+", line)
    ]
    title, *body = lines
    title = re.sub(r"^Page \d+: ", "", title)
    sentences = re.split(r"(?<=[.!?])\s+", " ".join(body))
    return [f"{title}\n{' '.join(sentences[i : i + 3])}" for i in range(0, len(sentences), 2)]


class KnowledgeBase:
    """Matches a question against short passages, then returns the whole pages they are on.

    Embeddings come from Chroma's built-in MiniLM model, which runs locally, so no
    API key is needed. It is downloaded once, the first time an index is built.
    """

    def __init__(self, documents_dir: Path, split: Callable[[str], list[str]] = split_passages):
        self._pages: dict[tuple[str, int], str] = {}
        passages, metadatas = [], []
        for pdf in sorted(Path(documents_dir).glob("*.pdf")):
            source = pdf.stem.replace("_", " ")
            for number, page in enumerate(PdfReader(pdf).pages, start=1):
                text = (page.extract_text() or "").strip()
                if text:
                    self._pages[source, number] = text
                    for passage in split(text):
                        passages.append(passage)
                        metadatas.append({"source": source, "page": number})
        client = chromadb.EphemeralClient(Settings(anonymized_telemetry=False))
        self._passages = client.create_collection(f"documents-{uuid.uuid4().hex}")
        self._passages.add(
            ids=[str(i) for i in range(len(passages))], documents=passages, metadatas=metadatas
        )

    def search(self, question: str, limit: int = 3) -> list[dict]:
        """The `limit` most relevant pages, best first."""
        found = self._passages.query(query_texts=[question], n_results=self._passages.count())
        ranked = dict.fromkeys((m["source"], m["page"]) for m in found["metadatas"][0])
        return [
            {"source": source, "page": page, "text": self._pages[source, page]}
            for source, page in list(ranked)[:limit]
        ]
