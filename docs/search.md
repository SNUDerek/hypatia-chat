# Document search

[Contributor guide](README.md) · [Architecture](architecture.md) · [Feature reference](features.md) · [Handoff](../search/HANDOFF.md)

The [search](../search/) stack provides offline, CPU-only retrieval over a curated document set. It is installed and verified but **not yet in use**. No collection exists and no chat path calls it. This page records the current state, test results and decisions still open. The [handoff](../search/HANDOFF.md) holds the original design rationale.

## Components

| Service | Image | Role |
| --- | --- | --- |
| `weaviate` | Weaviate 1.41.3, pinned by digest | Hybrid BM25 and vector search, persistent `weaviate_data` volume |
| `embedder` | `transformers-inference` with `intfloat/multilingual-e5-small` | 384-dimension multilingual embeddings, 512-token input limit, MIT licence |
| `reranker` | `reranker-transformers` with `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | Multilingual cross-encoder that reorders the top 20 hybrid candidates |

The stack runs as the separate `llm-search` Compose project. Models download when the images are built. The containers then run offline with `HF_HUB_OFFLINE=1`. Weaviate reaches the embedder and reranker on a private network. It publishes REST on `127.0.0.1:8092` and gRPC on `127.0.0.1:50051`, both loopback only. All containers drop capabilities, disallow privilege escalation, cap logs and have healthchecks. Together they use about 2.2 GB of RAM: Weaviate about 0.3–0.4 GB, the embedder about 0.8 GB and the reranker about 1.1 GB.

[rag_baseline.py](../search/rag_baseline.py) creates the schema, chunks and ingests `.md` and `.txt` files, runs hybrid search with reranking and assembles a token-budgeted prompt. It reads these environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `WEAVIATE_PORT` | 8092 | REST port |
| `WEAVIATE_GRPC_PORT` | 50051 | gRPC port, required by the v4 client |
| `SEARCH_COLLECTION` | `SharedDocs` | Target collection. Use another name for experiments |
| `SEARCH_TOKENIZATION` | `word` | BM25 tokenizer, `word` or `kagome_kr`. Fixed when the collection is created |

## Start and check

```sh
cd search
docker compose up -d --build --wait
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
curl -s 127.0.0.1:8092/v1/.well-known/ready -o /dev/null -w '%{http_code}\n'   # 200
curl -s 127.0.0.1:8092/v1/meta   # lists text2vec-transformers and reranker-transformers
```

Run the script with `.venv/bin/python -I rag_baseline.py init|ingest <dir>|query "<question>"` from `search/`. Do not run `init` for `SharedDocs` until tokenization is decided.

## Decisions still open

### BM25 tokenization

Tokenization cannot be changed after a collection is created. Changing it later means deleting and re-ingesting the collection. Tested on Weaviate 1.41.3 with temporary collections:

| Query against `백업 파일은 30일 동안 보관한다.` | `word` | `kagome_kr` |
| --- | --- | --- |
| `보관하나요 백업은` (inflected forms) | No match | Match |

| English query under `kagome_kr` | Result |
| --- | --- |
| `token rotate`, `Rotate`, `rotating tokens` | Match |
| `llama.cpp`, `q8_0`, `KV cache` | Match |

`word` splits on whitespace, so Korean keywords match only in their exact inflected form. `kagome_kr` analyzes Korean morphology and still handles English terms and identifiers. **Recommendation: `kagome_kr` for any corpus with Korean content.** Use `word` only for an English-only corpus.

### Corpus

No source folder has been chosen. Ingest reads `.md` and `.txt` files recursively. Each chunk's ID derives from its relative path and index, so re-ingesting the same root overwrites existing chunks. Ingest the same root each time so paths stay stable.

### Access control

Anonymous access is enabled. This is acceptable only while Weaviate is reachable from the host alone. Before connecting chat or users, enable API-key authentication and RBAC, and put retrieval behind a small internal service rather than exposing Weaviate.

## Verification results

Tested on 2026-12-17 against a throwaway collection containing this repository's Markdown docs and a short Korean note. The collection was deleted afterwards.

| Check | Result |
| --- | --- |
| Ingest | 68 chunks from 6 files in about 7 seconds, none failed |
| Retrieval latency | About 1.1 seconds median and 1.2 seconds maximum over 18 queries, mostly reranking. Expect more while the LLM is generating, because both use the CPU |
| Prompt assembly | 8 chunks, about 2,400 estimated tokens, under the 4,000-token budget |
| Vector check | Stored vectors have unit norm and match the embedder's output for the exact `passage: …` text. No property name is prepended and the image adds no prefix of its own |

Top results for sample queries:

| Query | Top result |
| --- | --- |
| How do I roll back after a failed model switch? | README, Change models |
| How is the API token rotated? | README, account and token section |
| 백업 파일은 며칠 동안 보관하나요? | Korean note, backup section |
| 모델을 교체할 때 MTP는 어떻게 되나요? | features.md, MTP and model switching (cross-language) |

## Fixes from the original bundle

- **Embedder normalization.** `download.py` reads `USE_SENTENCE_TRANSFORMERS_VECTORIZER` at build time. The original Dockerfile set it after the download, so the image used the plain transformers path and produced vectors with a norm of about 4.35. The variable now precedes the download. Ranking was unaffected because Weaviate uses cosine distance.
- **Deprecated setting.** `DEFAULT_VECTORIZER_MODULE` was removed. Weaviate 1.41 ignores it.
- **Redundant property flags.** `skip_vectorization` was removed. With `vector_config`, `source_properties=["embed_text"]` alone selects what is embedded.
- **Ports and pinning.** REST moved from 8080 to 8092. Images are pinned by digest instead of the placeholder tag.

## Known limitations

- **Code blocks are flattened.** The chunker joins paragraph lines with spaces, so a multi-line code block becomes one line. Fix this before ingesting code-heavy documentation.
- **Shrinking files leave orphans.** When a file produces fewer chunks than before, delete its chunks by `source` before re-ingesting.
- **Token counts are estimates.** `approx_tokens()` is a heuristic. Pass the model's tokenizer as `count_tokens` when integrating.
- **Context budget.** Retrieved context is capped at 4,000 tokens. The server allows 131,072 per slot, but CPU prompt processing runs at about 64 tokens per second, so 4,000 tokens already takes about a minute on a cold cache.
- **Benign startup warning.** On first boot Weaviate logs `failed to join cluster` before electing itself leader. A single node needs no action.

## Next steps

1. Decide tokenization and the source folder, then run `init` and `ingest`.
2. Enable API-key authentication and RBAC.
3. Wrap `retrieve()` in an internal service and call it from the [agent graph](../agent/graph.py).
4. Replace `approx_tokens()` with the model tokenizer and preserve code blocks when chunking.
5. Add per-user private collections with multi-tenancy, as planned in the [handoff](../search/HANDOFF.md).
6. Build a labelled Korean and English query set to tune `alpha`, candidate count and the embedder.
