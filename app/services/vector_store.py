

import uuid
import logging
import time
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct
from qdrant_client.http.exceptions import ResponseHandlingException
from app.config import QDRANT_HOST, QDRANT_PORT

logger = logging.getLogger(__name__)

# Initialize Qdrant client with a longer timeout
client = QdrantClient(
    host=QDRANT_HOST,
    port=QDRANT_PORT,
    timeout=600.0  # 10 minutes
)

VECTOR_SIZE = 1536
MAX_RETRIES = 5
RETRY_DELAY = 2  # seconds

def collection_exists(bot_id: str) -> bool:
    try:
        collections = client.get_collections().collections
        return any(c.name == bot_id for c in collections)
    except ResponseHandlingException as e:
        logger.error(f"Failed to fetch collections from Qdrant: {e}")
        return False
    except Exception as e:
        logger.exception(f"Unexpected error checking collection existence: {e}")
        return False

def init_collection(bot_id: str):
    if collection_exists(bot_id):
        return
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            client.create_collection(
                collection_name=bot_id,
                vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE)
            )
            logger.info(f"Collection '{bot_id}' created successfully.")
            return
        except Exception as e:
            logger.warning(f"Attempt {attempt}/{MAX_RETRIES} to create collection failed: {e}")
            time.sleep(RETRY_DELAY)
    logger.error(f"Failed to create collection '{bot_id}' after {MAX_RETRIES} attempts")


def store_chunks(bot_id, doc_id, doc_name, embeddings, chunks, file_path):
    """
    Store chunks in Qdrant with proper metadata for multi-bot support.
    """
    if not embeddings or not chunks:
        logger.warning("No embeddings or chunks to store.")
        return

    points = [
        PointStruct(
            id=str(uuid.uuid4()),
            vector=vector,
            payload={
                "text": text,
                "doc_id": doc_id,
                "source_pdf": doc_name,  # <<< added for dashboard & delete
                "doc_name": doc_name,
                "file_path": file_path
            }
        )
        for vector, text in zip(embeddings, chunks)
    ]

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            client.upsert(collection_name=bot_id, points=points)
            logger.info(f"Stored {len(points)} points in collection '{bot_id}'.")
            return
        except Exception as e:
            logger.warning(f"Attempt {attempt}/{MAX_RETRIES} to store points failed: {e}")
            time.sleep(RETRY_DELAY)
    logger.error(f"Failed to store points in collection '{bot_id}' after {MAX_RETRIES} attempts")

    logger.info(
    f"Storing chunks | bot={bot_id} | pdf={doc_name} | chunks={len(points)}"
)




def search(bot_id, embedding, limit=16, score_threshold=0.05):
    if not collection_exists(bot_id):
        logger.warning(f"Collection '{bot_id}' does not exist.")
        return []

    try:
        result = client.query_points(
            collection_name=bot_id,
            query=embedding,
            limit=limit,
            score_threshold=score_threshold
        )
        return [
            {
                "text": p.payload["text"],
                "doc_id": p.payload["doc_id"],
                "doc_name": p.payload["doc_name"],
                "file_path": p.payload["file_path"],
                "score": p.score
            }
            for p in result.points
        ]
    except Exception as e:
        logger.exception(f"Unexpected error querying Qdrant: {e}")
        return []
