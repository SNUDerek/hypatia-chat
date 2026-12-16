# CPU reranker: multilingual MiniLM cross-encoder (~118M) trained on mMARCO.
# Small enough to rerank ~20 candidates on CPU in a few hundred ms.
FROM cr.weaviate.io/semitechnologies/reranker-transformers@sha256:84faf4a5c5b2dcca51864ab8a430751c176ba4739a57ca6398a1f040c14dbc5c
RUN MODEL_NAME=cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 ./download.py
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1
