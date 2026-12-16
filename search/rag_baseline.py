"""Minimal Weaviate RAG baseline: hybrid search (BM25 + e5-small) -> cross-encoder rerank
-> token-budgeted context block for a small-context (8K) local LM.

Usage:
    python rag_baseline.py init                 # create the collection
    python rag_baseline.py ingest ./docs        # chunk + load .md / .txt files
    python rag_baseline.py query "your question"

Requires: pip install -r requirements.txt (weaviate-client 4.16+ for Configure.Vectors)

Environment: WEAVIATE_PORT (8092), WEAVIATE_GRPC_PORT (50051), SEARCH_COLLECTION
(SharedDocs) and SEARCH_TOKENIZATION (word or kagome_kr, fixed when the collection is created).
"""
from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path
from typing import Callable, Iterable

import weaviate
from weaviate.classes.config import Configure, DataType, Property, Tokenization
from weaviate.classes.query import HybridFusion, HybridVector, MetadataQuery, Rerank
from weaviate.util import generate_uuid5

COLLECTION = os.environ.get("SEARCH_COLLECTION", "SharedDocs")
HTTP_PORT = int(os.environ.get("WEAVIATE_PORT", "8092"))
GRPC_PORT = int(os.environ.get("WEAVIATE_GRPC_PORT", "50051"))

# --- Tunables ---------------------------------------------------------------
# The server now offers 131K tokens per slot, but CPU prefill runs at ~64 tok/s, so
# 4K tokens of context already costs about a minute on a cold cache. Raise with care.
CONTEXT_BUDGET_TOKENS = 4000
CHUNK_TARGET_TOKENS = 350   # also keeps chunks under e5-small's 512-token input limit
CHUNK_OVERLAP_TOKENS = 50
K_CANDIDATES = 20           # hybrid candidates passed to the reranker
K_FINAL_MAX = 8             # hard cap on chunks sent to the LM
ALPHA = 0.5                 # 0 = pure BM25, 1 = pure vector
# kagome_kr suits a mostly Korean corpus (needs ENABLE_TOKENIZER_KAGOME_KR).
BM25_TOKENIZATION = Tokenization(os.environ.get("SEARCH_TOKENIZATION", "word"))


def approx_tokens(text: str) -> int:
    """Crude token estimate. Replace with your LM tokenizer, e.g.
    lambda s: len(tok.encode(s, add_special_tokens=False))."""
    hangul = len(re.findall(r"[가-힣]", text))
    other = len(text) - hangul
    return math.ceil(hangul * 0.9 + other / 4)


# --- Schema -------------------------------------------------------------------
def create_collection(client: weaviate.WeaviateClient) -> None:
    if client.collections.exists(COLLECTION):
        print(f"{COLLECTION} already exists")
        return
    client.collections.create(
        COLLECTION,
        vector_config=Configure.Vectors.text2vec_transformers(
            name="default",
            source_properties=["embed_text"],  # only this property is embedded
            vectorize_collection_name=False,
        ),
        reranker_config=Configure.Reranker.transformers(),
        properties=[
            # BM25 + reranker + LM all read `text` (header + chunk body).
            Property(name="text", data_type=DataType.TEXT,
                     tokenization=BM25_TOKENIZATION, vectorize_property_name=False),
            # e5 needs "passage: " on documents; kept out of BM25 so the prefix
            # never pollutes keyword scoring.
            Property(name="embed_text", data_type=DataType.TEXT,
                     index_searchable=False, index_filterable=False,
                     vectorize_property_name=False),
            Property(name="title", data_type=DataType.TEXT,
                     tokenization=BM25_TOKENIZATION),
            Property(name="source", data_type=DataType.TEXT,
                     tokenization=Tokenization.FIELD),
            Property(name="chunk_idx", data_type=DataType.INT),
        ],
    )
    print(f"created {COLLECTION}")


# --- Chunking -----------------------------------------------------------------
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


def chunk_document(text: str, title: str,
                   count_tokens: Callable[[str], int] = approx_tokens) -> list[str]:
    """Heading-aware paragraph packing. Each chunk is prefixed with
    'title > section' so it stays interpretable on its own (helps BM25,
    the embedder, the reranker and the LM)."""
    sections: list[tuple[str, list[str]]] = []
    path: list[str] = []
    paras: list[str] = []
    buf: list[str] = []

    def flush_para():
        if buf:
            paras.append(" ".join(s.strip() for s in buf).strip())
            buf.clear()

    def flush_section():
        flush_para()
        if paras:
            sections.append((" > ".join([title, *path]), paras.copy()))
            paras.clear()

    for line in text.splitlines():
        m = HEADING_RE.match(line)
        if m:
            flush_section()
            level = len(m.group(1))
            path[:] = path[: level - 1] + [m.group(2).strip()]
        elif not line.strip():
            flush_para()
        else:
            buf.append(line)
    flush_section()

    chunks: list[str] = []
    for header, ps in sections:
        cur: list[str] = []
        cur_tok = 0
        for p in ps:
            pt = count_tokens(p)
            if cur and cur_tok + pt > CHUNK_TARGET_TOKENS:
                chunks.append(f"[{header}]\n" + "\n\n".join(cur))
                # carry overlap: keep trailing paragraphs up to the overlap budget
                tail, tail_tok = [], 0
                for q in reversed(cur):
                    qt = count_tokens(q)
                    if tail_tok + qt > CHUNK_OVERLAP_TOKENS:
                        break
                    tail.insert(0, q)
                    tail_tok += qt
                cur, cur_tok = tail, tail_tok
            if pt > CHUNK_TARGET_TOKENS:  # oversize paragraph: hard-split by sentences
                for piece in _split_long(p, count_tokens):
                    chunks.append(f"[{header}]\n{piece}")
                continue
            cur.append(p)
            cur_tok += pt
        if cur:
            chunks.append(f"[{header}]\n" + "\n\n".join(cur))
    return chunks


def _split_long(p: str, count_tokens: Callable[[str], int]) -> Iterable[str]:
    sents = re.split(r"(?<=[.!?。])\s+|(?<=다\.)\s*", p)
    cur, cur_tok = [], 0
    for s in sents:
        st = count_tokens(s)
        if cur and cur_tok + st > CHUNK_TARGET_TOKENS:
            yield " ".join(cur)
            cur, cur_tok = [], 0
        cur.append(s)
        cur_tok += st
    if cur:
        yield " ".join(cur)


# --- Ingest -------------------------------------------------------------------
def ingest_dir(client: weaviate.WeaviateClient, root: Path) -> None:
    col = client.collections.use(COLLECTION)
    files = [p for p in root.rglob("*") if p.suffix.lower() in {".md", ".txt"}]
    n = 0
    with col.batch.fixed_size(batch_size=32, concurrent_requests=1) as batch:
        for path in files:
            raw = path.read_text(encoding="utf-8", errors="replace")
            source = str(path.relative_to(root))
            for i, chunk in enumerate(chunk_document(raw, title=path.stem)):
                batch.add_object(
                    uuid=generate_uuid5(f"{source}#{i}"),  # idempotent re-ingest
                    properties={
                        "text": chunk,
                        "embed_text": f"passage: {chunk}",
                        "title": path.stem,
                        "source": source,
                        "chunk_idx": i,
                    },
                )
                n += 1
    failed = col.batch.failed_objects
    print(f"ingested {n} chunks from {len(files)} files; failed: {len(failed)}")
    for f in failed[:5]:
        print("  ", f.message)


# --- Retrieve -----------------------------------------------------------------
def retrieve(client: weaviate.WeaviateClient, question: str,
             count_tokens: Callable[[str], int] = approx_tokens) -> list[dict]:
    col = client.collections.use(COLLECTION)
    res = col.query.hybrid(
        query=question,                                   # BM25 side: raw question
        query_properties=["text", "title^2"],
        vector=HybridVector.near_text(query=f"query: {question}"),  # e5 query prefix
        target_vector="default",
        alpha=ALPHA,
        fusion_type=HybridFusion.RELATIVE_SCORE,
        limit=K_CANDIDATES,
        rerank=Rerank(prop="text", query=question),
        return_metadata=MetadataQuery(score=True),
        return_properties=["text", "title", "source", "chunk_idx"],
    )
    objs = sorted(res.objects,
                  key=lambda o: o.metadata.rerank_score or float("-inf"),
                  reverse=True)

    picked, used = [], 0
    for o in objs[:K_FINAL_MAX]:
        t = count_tokens(o.properties["text"])
        if used + t > CONTEXT_BUDGET_TOKENS:
            break
        picked.append({**o.properties,
                       "rerank_score": o.metadata.rerank_score,
                       "hybrid_score": o.metadata.score})
        used += t
    return picked


def build_context(chunks: list[dict]) -> str:
    return "\n\n".join(
        f"[{i}] (source: {c['source']})\n{c['text']}" for i, c in enumerate(chunks, 1)
    )


SYSTEM_PROMPT = (
    "Answer using only the numbered context passages. Cite passages as [n]. "
    "If the context does not contain the answer, say so."
)


def build_prompt(question: str, chunks: list[dict]) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Context:\n{build_context(chunks)}\n\nQuestion: {question}"},
    ]


# --- CLI ----------------------------------------------------------------------
def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    with weaviate.connect_to_local(port=HTTP_PORT, grpc_port=GRPC_PORT) as client:
        if cmd == "init":
            create_collection(client)
        elif cmd == "ingest":
            ingest_dir(client, Path(sys.argv[2]))
        elif cmd == "query":
            q = " ".join(sys.argv[2:])
            chunks = retrieve(client, q)
            for i, c in enumerate(chunks, 1):
                rr, hs = c["rerank_score"], c["hybrid_score"]
                print(f"[{i}] rerank={rr if rr is None else round(rr, 3)} "
                      f"hybrid={hs if hs is None else round(hs, 3)} "
                      f"{c['source']}#{c['chunk_idx']}")
            print("\n--- prompt ---")
            for m in build_prompt(q, chunks):
                print(f"<{m['role']}>\n{m['content']}\n")
        else:
            print(__doc__)


if __name__ == "__main__":
    main()
