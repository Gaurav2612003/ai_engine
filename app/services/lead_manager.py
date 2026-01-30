# ai_engine/app/services/lead_manager.py

import sqlite3
from app.db import get_conn
import random

def generate_otp(length: int = 6) -> str:
    return "".join([str(random.randint(0, 9)) for _ in range(length)])


def create_lead(bot_id: str, chat_id: str, phone_number: str) -> bool:
    """
    Mark this chat as a lead (normal chat entry).
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT OR IGNORE INTO leads (bot_id, chat_id, phone_number, type, created_at)
            VALUES (?, ?, ?, 'lead', datetime('now'))
        """, (bot_id, chat_id, phone_number))
        conn.commit()
        return True
    except Exception as e:
        print(f"Error creating lead: {e}")
        return False
    finally:
        conn.close()


def book_appointment(bot_id: str, chat_id: str, phone_number: str, otp: str) -> bool:
    """
    Mark this chat as an appointment (same table, type='appointment').
    """
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO leads (bot_id, chat_id, phone_number, type, otp, created_at)
            VALUES (?, ?, ?, 'appointment', ?, datetime('now'))
            ON CONFLICT(bot_id, chat_id)
            DO UPDATE SET
                type = 'appointment', otp = excluded.otp, created_at = excluded.created_at
        """, (bot_id, chat_id, phone_number, otp))
        conn.commit()
        return True
    except Exception as e:
        print(f"Error booking appointment: {e}")
        return False
    finally:
        conn.close()
