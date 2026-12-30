from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import CHROMA_DIR, ROOT
from app.llm import get_llm, hosted_available, mark_hosted_failed
from app.models import RagAnswer

FAQ_PATHS = [ROOT / "data" / "faq.md", ROOT / "data" / "prices.md"]
INDEX_PATH = Path(CHROMA_DIR) / "faq_index.json"


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9₹]+", text.lower())


class FaqRag:
    def __init__(self) -> None:
        self.chunks: list[dict] = []
        self._load_or_build()
        self.prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You answer HomeFix Care customer questions using only the provided FAQ and price list. "
                    "If the answer is not explicitly in the context, set found=false and say you do not know. "
                    "Never invent a repair total.",
                ),
                ("human", "Question: {question}\n\nContext:\n{context}"),
            ]
        )

    def _load_or_build(self) -> None:
        Path(CHROMA_DIR).mkdir(parents=True, exist_ok=True)
        if INDEX_PATH.exists():
            self.chunks = json.loads(INDEX_PATH.read_text(encoding="utf-8"))["chunks"]
            return
        splitter = RecursiveCharacterTextSplitter(chunk_size=400, chunk_overlap=60)
        docs: list[Document] = []
        for path in FAQ_PATHS:
            text = path.read_text(encoding="utf-8")
            for chunk in splitter.split_text(text):
                docs.append(Document(page_content=chunk, metadata={"source": path.name}))
        self.chunks = [
            {"text": doc.page_content, "source": doc.metadata.get("source", "faq"), "tokens": _tokenize(doc.page_content)}
            for doc in docs
        ]
        INDEX_PATH.write_text(json.dumps({"chunks": self.chunks}), encoding="utf-8")

    def retrieve(self, question: str, k: int = 3) -> list[dict]:
        query = Counter(_tokenize(question))
        scored = []
        for chunk in self.chunks:
            tokens = Counter(chunk.get("tokens") or _tokenize(chunk["text"]))
            overlap = sum((query & tokens).values())
            norm = math.sqrt(sum(query.values()) * sum(tokens.values())) or 1
            scored.append((overlap / norm, chunk))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [chunk for _score, chunk in scored[:k]]

    def answer(self, question: str) -> RagAnswer:
        hits = self.retrieve(question)
        context = "\n\n".join(chunk["text"] for chunk in hits)
        sources = sorted({chunk["source"] for chunk in hits})
        messages = self.prompt.format_messages(question=question, context=context)

        try:
            llm = get_llm().with_structured_output(RagAnswer)
            result = llm.invoke(messages)
        except Exception:
            mark_hosted_failed()
            os.environ["LLM_PROVIDER"] = "local"
            result = get_llm().with_structured_output(RagAnswer).invoke(messages)

        if isinstance(result, RagAnswer):
            result.sources = sources
            if not result.found:
                result.answer = (
                    "I do not have that information in the FAQ or price list. I will pass this to a human."
                )
            return result
        return RagAnswer(found=False, answer=str(result), sources=sources)
