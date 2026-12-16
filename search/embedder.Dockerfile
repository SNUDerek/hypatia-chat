# CPU embedder: multilingual-e5-small (118M, MIT, 384-dim, 512-token max input).
# Weights are downloaded at build time, so the container runs fully offline.
FROM cr.weaviate.io/semitechnologies/transformers-inference@sha256:b0b0abe7b99d2ca423f96915182aa1e17ae85b8b84dae6789c1647f29a893e5a
# download.py reads this at build time to save a sentence-transformers model
# (mean pooling and normalization from e5's own config), so set it before RUN.
# e5 "query: "/"passage: " prefixes are added by rag_baseline.py, not by the image.
ENV USE_SENTENCE_TRANSFORMERS_VECTORIZER=true
RUN MODEL_NAME=intfloat/multilingual-e5-small ./download.py
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1
