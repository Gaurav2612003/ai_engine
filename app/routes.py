from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Query
from app.services.pdf_loader import load_pdf
from app.services.chunker import chunk_text
from app.services.embeddings import embed_texts
from app.services.vector_store import init_collection, store_chunks
from app.services.rag import ask_question
from app.request import AskRequest
from app.config import DOCS_DIR
import uuid, os, logging
from fastapi.responses import FileResponse
from pathlib import Path

############################################
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue
############################################


router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)
MIN_CHARS = 10

# Qdrant client (reuse your existing connection)
client = QdrantClient(url="http://localhost:6333")  # change if using cloud
############################################


def process_ingest(bot_id: str, filename: str, file_bytes: bytes):
    # Create doc folder
    doc_id = str(uuid.uuid4())
    doc_dir = os.path.join(DOCS_DIR, bot_id, doc_id)
    os.makedirs(doc_dir, exist_ok=True)

    # Save PDF file
    file_path = os.path.join(doc_dir, filename)
    with open(file_path, "wb") as f:
        f.write(file_bytes)

    # Extract text
    text = load_pdf(file_bytes)

    # Chunk text
    chunks = chunk_text(text)
    filtered_chunks = [c for c in chunks if len(c.strip()) >= MIN_CHARS]

    # Initialize collection
    init_collection(bot_id)

    # Create embeddings
    embeddings = embed_texts(filtered_chunks)

    #  store chunks
    #init_collection(bot_id)
    store_chunks(bot_id, doc_id, filename, embeddings, filtered_chunks, file_path)

    return {
        "status": "completed",
        "doc_id": doc_id,
        "file": filename,
        "num_chunks": len(filtered_chunks)
    }




@router.post("/ingest")
async def ingest(bot_id: str = Form(...), file: UploadFile = File(...)):
    try:
        file_bytes = await file.read()
        result = process_ingest(bot_id, file.filename, file_bytes)
        return result
    except Exception as e:
        logger.exception(f"Failed to ingest file: {e}")
        raise HTTPException(status_code=500, detail="Failed to ingest file.")


@router.post("/ask")
def ask(data: AskRequest):
    return ask_question(data.bot_id, data.chat_id, data.question)



BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "storage" / "chat.db"

@router.get("/download/chat-memory")
def download_chat_memory():
    if not DB_PATH.exists():
        raise HTTPException(status_code=404, detail="Database not found")

    return FileResponse(
        path=DB_PATH,
        filename="chat_memory.db",
        media_type="application/octet-stream"
    )





@router.get("/collections")
def get_collections():
    """
    Fetch all bot collections (bot_ids) from Qdrant.
    """
    try:
        collections = client.get_collections().collections
        bot_ids = [c.name for c in collections]
        return {"collections": bot_ids}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching collections: {e}")



# Fetch PDFs for a specific bot

@router.get("/pdfs")
def get_uploaded_pdfs(bot_id: str):
    """
    Fetch unique PDF filenames stored in Qdrant for a given bot.
    """
    try:
        pdfs = set()
        offset = None

        while True:
            points, offset = client.scroll(
                collection_name=bot_id,
                with_payload=True,
                limit=1000,
                offset=offset
            )

            for point in points:
                payload = point.payload or {}
                if "source_pdf" in payload:
                    pdfs.add(payload["source_pdf"])

            if offset is None:
                break

        return {"pdfs": sorted(pdfs)}

    except Exception as e:
        logger.exception(f"Error fetching PDFs for bot '{bot_id}': {e}")
        raise HTTPException(status_code=500, detail=str(e))



# Delete PDF for a specific bot
from qdrant_client.models import FilterSelector

@router.post("/delete_pdf")
def delete_pdf(bot_id: str, pdf_name: str):
    try:
        client.delete(
            collection_name=bot_id,
            points_selector=FilterSelector(
                filter=Filter(
                    must=[
                        FieldCondition(
                            key="source_pdf",
                            match=MatchValue(value=pdf_name)
                        )
                    ]
                )
            )
        )

        return {
            "message": f"PDF '{pdf_name}' deleted successfully from bot '{bot_id}'."
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error deleting PDF: {e}"
        )
