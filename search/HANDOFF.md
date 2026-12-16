# Handoff: Local RAG baseline on Weaviate

## Goal

Stand up a self-hosted, **offline, CPU-only** retrieval service that adds document search and RAG over a curated doc set to a local LLM pipeline (used alongside Claude).

- **Consumer:** a local LM, originally with an **8K-token context**, so retrieval must return a small, well-ordered set of chunks. The server now offers 131,072 tokens per slot, but CPU prompt processing runs at about 64 tokens per second, so the 4K retrieval budget still holds: it costs about a minute on a cold cache.
- **Users:** a small multi-user team.
  - **Milestone 1 (current):** one shared, general-knowledge store.
  - **Milestone 2:** per-user private doc stores alongside the shared store.
- **Priorities:** low resource use, low latency, reasonable quality. Get it functional first; a formal recall evaluation comes later.

## Files in this bundle

| File | Purpose |
|---|---|
| `compose.yaml` | Weaviate + embedder + reranker containers, CPU-only, bound to localhost |
| `embedder.Dockerfile` | Custom `transformers-inference` image with `intfloat/multilingual-e5-small` baked in |
| `reranker.Dockerfile` | Custom `reranker-transformers` image with `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` baked in |
| `rag_baseline.py` | Schema creation, heading-aware chunking, ingest, hybrid+rerank retrieval, token-budgeted prompt assembly, CLI |

**Status (2026-12-17):** running on this host with Weaviate 1.41.3 and `weaviate-client` 4.25.1. Setup steps 1–7 pass against a throwaway collection of this repo's docs plus a Korean note: 68 chunks ingested in about 7 s, retrieval about 1.1 s median with reranking, and the stack uses about 2.2 GB of RAM. The `SharedDocs` collection has not been created yet because BM25 tokenization is still undecided. See [Document search](../README.md#document-search) for operation.

Changes from the original bundle:

- Images are pinned by digest, with REST on host port 8092 instead of 8080 and gRPC on 50051, both loopback only. The containers drop all capabilities and have healthchecks.
- `USE_SENTENCE_TRANSFORMERS_VECTORIZER` now comes **before** the model download in `embedder.Dockerfile`. `download.py` reads it at build time, so setting it afterward produced unnormalized vectors from the plain transformers path. Ranking was unaffected because Weaviate uses cosine distance.
- `DEFAULT_VECTORIZER_MODULE` was removed. Weaviate 1.41 ignores it.
- `skip_vectorization` was removed from properties. With `vector_config`, `source_properties` alone selects what is embedded, and the client warned that the flag has no effect.
- `rag_baseline.py` reads `WEAVIATE_PORT`, `WEAVIATE_GRPC_PORT`, `SEARCH_COLLECTION` and `SEARCH_TOKENIZATION` from the environment.

## Decisions so far, with rationale

### Vector DB: Weaviate (self-hosted, single node)
- **Why Weaviate:**
  - Native hybrid search (BM25 + vector).
  - Native multi-tenancy with one shard per tenant, so BM25 statistics are per tenant.
  - RBAC can be scoped to tenants, giving DB-enforced isolation for per-user stores.
  - The owner has prior Weaviate experience.
- **Alternatives considered and rejected:**
  - **Qdrant:** solid choice. Rejected because its JWT RBAC has been collection-scoped only since payload-filter restrictions were removed in 1.16.
  - **LanceDB / sqlite-vec:** embedded, with no server or auth layer, which doesn't suit multi-user use.
  - **Milvus, Elasticsearch, OpenSearch:** too heavy for this scale.
- **Plan for multi-tenancy (milestone 2):**
  - Keep the shared store as its own collection without multi-tenancy.
  - Put per-user stores in a separate **multi-tenancy-enabled** collection with the **same vectorizer and reranker config**.
  - A single Weaviate query cannot span tenants or collections, so query both and fuse the results in application code (RRF or a merge on reranker score).

### Embedding inside Weaviate (`text2vec-transformers`)
- **Model:** `intfloat/multilingual-e5-small`
  - 118M parameters, MIT licence, 384 dimensions, 512-token max input.
  - Chosen for CPU query latency plus usable Korean/English multilingual quality.
- **Upgrade path if quality is insufficient:**
  - `Qwen3-Embedding-0.6B` (Apache 2.0, heavier, needs a query instruction).
  - `EmbeddingGemma` (Gemma licence).
  - Avoid the jina v5 models (CC BY-NC licence) for team use.
- **e5 prefix handling.** Weaviate does not add asymmetric prefixes, so the code handles them:
  - **Documents:** property `embed_text = "passage: " + chunk` is the **only** vectorized property (`source_properties=["embed_text"]`). It is not searchable, so BM25 never sees the prefix.
  - **Queries:** `hybrid(query=<raw question>, vector=HybridVector.near_text(query="query: " + question))`. BM25 gets the raw text; the vector side gets the prefixed text.
  - `vectorize_property_name=False` is set explicitly, because the client defaults it to `True`, which would add the property name to the embedded text.
- `USE_SENTENCE_TRANSFORMERS_VECTORIZER=true` is set in the embedder image **before** `download.py` runs so the container uses sentence-transformers pooling and normalization instead of its own default pooling. Verified: stored vectors have unit norm and match the embedder's output for the exact `passage: …` text, with no property name prepended. The image's own `USE_QUERY_PASSAGE_PREFIXES` option is off, so prefixes are never applied twice.

### Reranking (`reranker-transformers`)
- **Model:** `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (~118M, multilingual).
- **Why rerank at all:** with an 8K context only about 5–8 chunks fit, so the order of the top results matters.
- **Settings:** rerank the top **20** hybrid candidates (`K_CANDIDATES`). On CPU this is the dominant latency cost; lower it to 10–15 if needed.
- **If a GPU becomes available:** switch to `BAAI/bge-reranker-v2-m3` over the top 30–50.

### Hybrid search settings
- Fusion: `HybridFusion.RELATIVE_SCORE`.
- `alpha=0.5` (0 = pure BM25, 1 = pure vector).
- `query_properties=["text", "title^2"]`.
- BM25 tokenization: `Tokenization.WORD` by default. For a Korean-heavy corpus use `Tokenization.KAGOME_KR`.
  - The compose file already sets `ENABLE_TOKENIZER_KAGOME_KR=true`.
  - **Tokenization cannot be changed after the collection is created**, so decide before running `init`.
  - Verified on 1.41.3: the Korean query `보관하나요 백업은` matched `백업 파일은 30일 동안 보관한다.` with `kagome_kr` but not with `word`. English keyword queries also matched under `kagome_kr`, so it suits a mixed corpus.

### Chunking and context budget
- **Chunk size:** ~350 tokens with ~50 tokens of overlap. This also keeps chunks under e5's 512-token input limit.
- **Splitting:** heading-aware (markdown `#` headings), packing whole paragraphs. Oversized paragraphs are split at sentence boundaries (including the Korean `다.` ending).
- **Headers:** every chunk is prefixed with `[title > section > subsection]`. This helps BM25, the embedder, the reranker and the LM.
- **Context budget for the 8K window:**
  - ~4000 tokens for retrieved context (`CONTEXT_BUDGET_TOKENS`)
  - ~500 for the system prompt
  - ~1–1.5K for history plus the question
  - ~1–1.5K reserved for the answer
- Chunks are added in reranker order until the budget runs out, capped at `K_FINAL_MAX=8`.
- **Token counting:** `approx_tokens()` is a heuristic placeholder and **must be replaced with the local LM's tokenizer**. Every token-counting function takes a `count_tokens` argument for this.

### Data model (`SharedDocs` collection)

| Property | Type | BM25 | Vectorized | Notes |
|---|---|---|---|---|
| `text` | text | yes | no | header + chunk body; used by BM25, the reranker and the LM |
| `embed_text` | text | no | **yes** | `"passage: " + text` |
| `title` | text | yes (×2 boost) | no | file stem |
| `source` | text (`FIELD`) | no | no | path relative to the ingest root |
| `chunk_idx` | int | no | no | |

- Object UUID = `generate_uuid5(f"{source}#{chunk_idx}")`, so re-ingesting a file overwrites its chunks.
- Known gap: if a file shrinks, chunks beyond its new length are orphaned. Delete them by `source` before re-ingesting.

## Setup steps on the server

1. **Prerequisites:** Docker with the compose plugin; Python 3.10+; `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` (4.16+ required for `Configure.Vectors`).
2. **Pin the Weaviate image.** Done: 1.41.3 by digest. `ENABLE_TOKENIZER_KAGOME_KR` works on this version. Bump the digest deliberately when upgrading.
3. **Build and start:** run `docker compose up -d --build --wait`. Model weights download at **build** time; after that everything runs offline.
4. **Health checks:**
   - `curl 127.0.0.1:8092/v1/.well-known/ready`
   - `curl 127.0.0.1:8092/v1/meta`: both modules should be listed.
5. **Choose BM25 tokenization** (see above), then run `python rag_baseline.py init`.
6. **Ingest:** run `python rag_baseline.py ingest <docs_dir>`. Only `.md` and `.txt` files are read for now. Check the reported count of failed objects.
7. **Smoke test:** run `python rag_baseline.py query "<question>"`. Check that rerank and hybrid scores are populated and that the prompt fits the budget.
8. **Integrate:** call `retrieve()` and `build_prompt()` from the LM pipeline, passing the real tokenizer as `count_tokens`.

## Likely first-run issues to check

- `metadata.rerank_score` is `None`: the reranker isn't wired up. Check `RERANKER_INFERENCE_API` and the reranker container logs.
- Vectorizer errors on insert: check `TRANSFORMERS_INFERENCE_API` and the embedder container logs. Make sure the custom image built successfully.
- `HybridVector.near_text` combined with `target_vector="default"` is rejected: adjust to whatever the pinned server version accepts.
- `title^2` boost syntax in `query_properties` is rejected: drop the boost.
- gRPC port 50051 not reachable: the v4 client needs it.

## TODO / next steps

1. **Before any team access:** turn off anonymous access and enable API-key auth plus RBAC. Expose the DB only to the retrieval service, never directly to users.
2. Replace `approx_tokens` with the local LM's tokenizer.
3. **Milestone 2:** create a per-user collection with multi-tenancy enabled (one tenant per user, `auto_tenant_creation` optional) and the same vectorizer and reranker config. Update `retrieve()` to query the shared collection and the user's tenant, then fuse the results.
4. Wrap retrieval in a small service (HTTP or MCP) so clients never talk to Weaviate directly. This also keeps the DB swappable.
5. Extend ingest to PDF, HTML and DOCX; add deletion by `source`; detect changed files with a content hash.
6. Keep fenced code blocks intact when chunking. The paragraph packer joins lines with spaces, so a multi-line shell or Python block becomes one line.
7. **Evaluation (later):** build ~100 labeled Korean and English queries from the real corpus. Measure recall@20 after fusion and p95 latency. Use the results to tune `alpha` and `K_CANDIDATES` and to compare embedders.

## Constraints and preferences

- Fully local and offline at runtime: no external embedding or LLM APIs.
- CPU-first; a GPU may be available later.
- The corpus may mix Korean and English; tokenization and model choices must stay multilingual.
- Prefer permissive licences (Apache, MIT) for team use.
