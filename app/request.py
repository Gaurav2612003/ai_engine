from pydantic import BaseModel

class IngestRequest(BaseModel):
    bot_id: str
    file_path: str

class AskRequest(BaseModel):
    bot_id: str
    chat_id: str
    question: str

