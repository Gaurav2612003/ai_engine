# ai_engine/app/services/chat_memory.py

from app.db import save_message, get_chat_history

def add_message(bot_id: str, chat_id: str, role: str, content: str, 
                phone_number: str = "9999999999", language: str = "en"):
    """
    Add a message to chat memory.
    
    Args:
        bot_id: Bot identifier
        chat_id: Chat identifier
        role: 'user' or 'assistant'
        content: Message content
        phone_number: User's phone number (optional)
        language: Language code 'en' or 'hi' (optional)
    """
    save_message(bot_id, chat_id, phone_number, role, content, language)


def get_history(bot_id: str, chat_id: str, limit: int = 50):
    """
    Get chat history for a conversation.
    
    Args:
        bot_id: Bot identifier
        chat_id: Chat identifier
        limit: Maximum number of messages to retrieve (default: 50)
        
    Returns:
        List of dictionaries with 'role' and 'content' keys
    """
    return get_chat_history(chat_id, bot_id, limit)