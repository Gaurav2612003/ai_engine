# ai_engine/app/db.py
import sqlite3
from pathlib import Path
import logging
from contextlib import contextmanager
from datetime import datetime

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent.parent
STORAGE_DIR = BASE_DIR / "storage"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
DB_FILE = STORAGE_DIR / "chat.db"


def _check_memory_table_exists() -> bool:
    """Check if memory table exists."""
    try:
        conn = sqlite3.connect(DB_FILE, check_same_thread=False)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='memory'")
        exists = cur.fetchone() is not None
        conn.close()
        return exists
    except Exception:
        return False


@contextmanager
def get_conn(skip_init=False):
    """Context manager for database connections with automatic cleanup."""
    if not skip_init:
        _ensure_db_initialized()
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    try:
        yield conn
    except Exception as e:
        logger.error(f"Database error: {e}")
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_db_initialized():
    """Ensure database and tables exist before any operation."""
    if not DB_FILE.exists():
        logger.info("Database doesn't exist, initializing...")
        init_db()
    else:
        # Check if memory table exists
        if not _check_memory_table_exists():
            logger.info("Memory table doesn't exist, initializing...")
            init_db()


def init_db():
    """Create consolidated memory table with all unique columns."""
    # Use skip_init=True to avoid circular dependency
    with get_conn(skip_init=True) as conn:
        cur = conn.cursor()
        
        # Drop old tables if they exist
        cur.execute("DROP TABLE IF EXISTS chat_memory")
        cur.execute("DROP TABLE IF EXISTS leads")
        cur.execute("DROP TABLE IF EXISTS chat_state")
        
        # Create single consolidated memory table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bot_id TEXT NOT NULL,
                chat_id TEXT NOT NULL,
                phone_number TEXT NOT NULL DEFAULT '9999999999',
                role TEXT CHECK(role IN ('user', 'assistant') OR role IS NULL),
                content TEXT,
                language TEXT NOT NULL DEFAULT 'en',
                type TEXT NOT NULL CHECK(type IN ('message', 'lead', 'appointment')),
                topic TEXT,
                otp TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create indexes for better performance
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_memory_bot_chat 
            ON memory(bot_id, chat_id)
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_memory_type 
            ON memory(type)
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_memory_created 
            ON memory(created_at DESC)
        """)
        
        conn.commit()
        logger.info("Database initialized successfully with consolidated memory table")


def save_message(bot_id: str, chat_id: str, phone_number: str, 
                 role: str, content: str, language: str = "en"):
    """
    Save a chat message to memory table.
    
    Args:
        bot_id: Bot identifier
        chat_id: Chat identifier
        phone_number: User's phone number
        role: 'user' or 'assistant'
        content: Message content
        language: Language code ('en' or 'hi')
    """
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO memory 
                (bot_id, chat_id, phone_number, role, content, language, type, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'message', datetime('now'))
            """, (bot_id, chat_id, phone_number, role, content, language))
            conn.commit()
            logger.info(f"Saved {role} message for chat {chat_id}")
    except Exception as e:
        logger.error(f"Failed to save message: {e}")
        raise


def save_lead(bot_id: str, chat_id: str, phone_number: str, 
              language: str = "en", topic: str = None):
    """
    Save a lead entry to memory table.
    Updates topic if a better one is detected.
    
    Args:
        bot_id: Bot identifier
        chat_id: Chat identifier
        phone_number: User's phone number
        language: Language code
        topic: Topic of interest (loan/investment/finance)
    """
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            # Check if lead already exists
            cur.execute("""
                SELECT id, topic FROM memory 
                WHERE bot_id = ? AND chat_id = ? AND type = 'lead'
            """, (bot_id, chat_id))
            
            existing = cur.fetchone()
            
            if existing is None:
                # Create new lead
                cur.execute("""
                    INSERT INTO memory 
                    (bot_id, chat_id, phone_number, language, topic, type, created_at)
                    VALUES (?, ?, ?, ?, ?, 'lead', datetime('now'))
                """, (bot_id, chat_id, phone_number, language, topic or 'other'))
                conn.commit()
                logger.info(f"Saved lead for chat {chat_id}, topic: {topic}")
            else:
                # Update topic if new topic is more specific than 'other'
                existing_topic = existing[1]
                if topic and topic != 'other' and existing_topic == 'other':
                    cur.execute("""
                        UPDATE memory 
                        SET topic = ?, language = ?
                        WHERE bot_id = ? AND chat_id = ? AND type = 'lead'
                    """, (topic, language, bot_id, chat_id))
                    conn.commit()
                    logger.info(f"Updated lead topic from '{existing_topic}' to '{topic}' for chat {chat_id}")
    except Exception as e:
        logger.error(f"Failed to save lead: {e}")
        raise


def save_appointment(bot_id: str, chat_id: str, phone_number: str, 
                     otp: str, language: str = "en", topic: str = None):
    """
    Save an appointment booking to memory table.
    
    Args:
        bot_id: Bot identifier
        chat_id: Chat identifier
        phone_number: User's phone number
        otp: Generated OTP code
        language: Language code
        topic: Topic of interest
    """
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO memory 
                (bot_id, chat_id, phone_number, language, topic, otp, type, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'appointment', datetime('now'))
            """, (bot_id, chat_id, phone_number, language, topic, otp))
            conn.commit()
            logger.info(f"Saved appointment for chat {chat_id}, OTP: {otp}")
    except Exception as e:
        logger.error(f"Failed to save appointment: {e}")
        raise


def get_chat_history(chat_id: str, bot_id: str, limit: int = 10):
    """
    Get chat history for a conversation.
    
    Args:
        chat_id: Chat identifier
        bot_id: Bot identifier
        limit: Maximum number of messages to retrieve
        
    Returns:
        List of message dictionaries with role and content
    """
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT role, content FROM memory
                WHERE chat_id = ? AND bot_id = ? AND type = 'message'
                ORDER BY created_at ASC
                LIMIT ?
            """, (chat_id, bot_id, limit))
            
            rows = cur.fetchall()
            return [{"role": row[0], "content": row[1]} for row in rows]
    except Exception as e:
        logger.error(f"Failed to get chat history: {e}")
        return []


def get_chat_language(chat_id: str, bot_id: str) -> str:
    """
    Get the current language for a chat from the last message.
    
    Args:
        chat_id: Chat identifier
        bot_id: Bot identifier
        
    Returns:
        Language code ('en' or 'hi')
    """
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT language FROM memory
                WHERE chat_id = ? AND bot_id = ?
                ORDER BY created_at DESC
                LIMIT 1
            """, (chat_id, bot_id))
            row = cur.fetchone()
            if row:
                return row[0] or "en"
            return "en"
    except Exception as e:
        logger.error(f"Failed to get chat language: {e}")
        return "en"


def set_chat_language(chat_id: str, bot_id: str, language: str):
    """
    Update language in the most recent memory entry.
    
    Args:
        chat_id: Chat identifier
        bot_id: Bot identifier
        language: Language code to set
    """
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("""
                UPDATE memory
                SET language = ?
                WHERE chat_id = ? AND bot_id = ?
                AND id = (
                    SELECT id FROM memory
                    WHERE chat_id = ? AND bot_id = ?
                    ORDER BY created_at DESC
                    LIMIT 1
                )
            """, (language, chat_id, bot_id, chat_id, bot_id))
            conn.commit()
    except Exception as e:
        logger.error(f"Failed to set chat language: {e}")


def get_conversation_state(chat_id: str, bot_id: str) -> str:
    """
    Determine conversation state based on message count.
    
    Args:
        chat_id: Chat identifier
        bot_id: Bot identifier
        
    Returns:
        'greeting', 'waiting_language', or 'asking'
    """
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT COUNT(*) FROM memory
                WHERE chat_id = ? AND bot_id = ? AND type = 'message'
            """, (chat_id, bot_id))
            count = cur.fetchone()[0]
            
            if count == 0:
                return "greeting"
            elif count <= 2:
                return "waiting_language"
            else:
                return "asking"
    except Exception as e:
        logger.error(f"Failed to get conversation state: {e}")
        return "greeting"


def get_all_leads(bot_id: str = None):
    """
    Get all leads, optionally filtered by bot_id.
    
    Args:
        bot_id: Optional bot identifier to filter by
        
    Returns:
        List of lead dictionaries
    """
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            if bot_id:
                cur.execute("""
                    SELECT id, bot_id, chat_id, phone_number, language, topic, created_at
                    FROM memory
                    WHERE bot_id = ? AND type = 'lead'
                    ORDER BY created_at DESC
                """, (bot_id,))
            else:
                cur.execute("""
                    SELECT id, bot_id, chat_id, phone_number, language, topic, created_at
                    FROM memory
                    WHERE type = 'lead'
                    ORDER BY created_at DESC
                """)
            
            rows = cur.fetchall()
            return [{
                "id": r[0],
                "bot_id": r[1],
                "chat_id": r[2],
                "phone_number": r[3],
                "language": r[4],
                "topic": r[5],
                "created_at": r[6]
            } for r in rows]
    except Exception as e:
        logger.error(f"Failed to get leads: {e}")
        return []


def get_all_appointments(bot_id: str = None):
    """
    Get all appointments, optionally filtered by bot_id.
    
    Args:
        bot_id: Optional bot identifier to filter by
        
    Returns:
        List of appointment dictionaries
    """
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            if bot_id:
                cur.execute("""
                    SELECT id, bot_id, chat_id, phone_number, language, topic, otp, created_at
                    FROM memory
                    WHERE bot_id = ? AND type = 'appointment'
                    ORDER BY created_at DESC
                """, (bot_id,))
            else:
                cur.execute("""
                    SELECT id, bot_id, chat_id, phone_number, language, topic, otp, created_at
                    FROM memory
                    WHERE type = 'appointment'
                    ORDER BY created_at DESC
                """)
            
            rows = cur.fetchall()
            return [{
                "id": r[0],
                "bot_id": r[1],
                "chat_id": r[2],
                "phone_number": r[3],
                "language": r[4],
                "topic": r[5],
                "otp": r[6],
                "created_at": r[7]
            } for r in rows]
    except Exception as e:
        logger.error(f"Failed to get appointments: {e}")
        return []


# Auto-initialize database when this module is imported
try:
    if not DB_FILE.exists() or not _check_memory_table_exists():
        logger.info("Initializing database...")
        init_db()
        logger.info("✅ Database initialized successfully")
except Exception as e:
    logger.warning(f"Database initialization check: {e}")