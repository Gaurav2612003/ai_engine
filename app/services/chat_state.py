# ai_engine/app/services/chat_state.py

from app.db import (
    get_chat_language,
    set_chat_language,
    get_conversation_state,
    get_chat_history
)
from typing import Dict, Optional

def get_chat_state(chat_id: str, bot_id: str) -> dict:
    """
    Get the current state and language for a chat.
    
    NOTE: This function is kept for backward compatibility.
    The new architecture stores language in the memory table and 
    determines state from message count, so there's no separate chat_state table.
    
    Args:
        chat_id: Chat identifier
        bot_id: Bot identifier
        
    Returns:
        Dictionary with 'language' and 'current_state' keys
    """
    language = get_chat_language(chat_id, bot_id)
    current_state = get_conversation_state(chat_id, bot_id)
    
    return {
        "language": language,
        "current_state": current_state
    }


def update_chat_state(
    chat_id: str,
    bot_id: str,
    language: Optional[str] = None,
    current_state: Optional[str] = None
):
    """
    Update chat state (language).
    
    NOTE: This function is kept for backward compatibility.
    In the new architecture:
    - Language is stored in memory table and updated via set_chat_language()
    - State is calculated from message count, not stored
    
    Args:
        chat_id: Chat identifier
        bot_id: Bot identifier
        language: Language code to set ('en' or 'hi')
        current_state: IGNORED - state is now calculated, not stored
    """
    if language:
        set_chat_language(chat_id, bot_id, language)
    
    # current_state is ignored because it's now calculated from message count
    # via get_conversation_state() function


def get_chat_history_legacy(chat_id: str, bot_id: str) -> list[dict]:
    """
    Get chat history (legacy function name).
    
    NOTE: This is a wrapper for backward compatibility.
    Prefer using get_chat_history() from app.db directly.
    
    Args:
        chat_id: Chat identifier
        bot_id: Bot identifier
        
    Returns:
        List of dictionaries with 'role' and 'content' keys
    """
    return get_chat_history(chat_id, bot_id)