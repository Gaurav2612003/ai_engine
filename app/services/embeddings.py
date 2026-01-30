import re
from typing import List
from app.config import openai_client, EMBED_MODEL

MAX_BATCH_SIZE = 40
MIN_CHARS = 3

def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()

def embed_texts(texts: List[str]) -> List[List[float]]:
    cleaned = [_normalize(t) for t in texts if len(_normalize(t)) >= MIN_CHARS]

    if not cleaned:
        return []

    embeddings = []

    for i in range(0, len(cleaned), MAX_BATCH_SIZE):
        batch = cleaned[i:i + MAX_BATCH_SIZE]
        response = openai_client.embeddings.create(
            model=EMBED_MODEL,
            input=batch
        )
        embeddings.extend([d.embedding for d in response.data])

    return embeddings
