# ai_engine/app/services/rag.py

from app.config import openai_client, LLM_MODEL
from app.services.embeddings import embed_texts
from app.services.vector_store import search, collection_exists
from app.db import (
    save_message, 
    save_lead, 
    save_appointment,
    get_chat_history,
    get_chat_language,
    set_chat_language,
    get_conversation_state
)
from app.response_messages import ENG_MESSAGES, HINDI_MESSAGES
import logging
import random
import string

# Setup simple logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def get_messages(lang: str):
    """Get message templates based on language."""
    if not lang:
        return ENG_MESSAGES
    lang = str(lang).strip().lower()
    if lang.startswith("hi"):
        return HINDI_MESSAGES
    return ENG_MESSAGES


def detect_topic(question: str, chat_history: list = None) -> str:
    """
    Detect if user is asking about loan, investment, finance or other.
    Looks at current question and chat history for better topic detection.
    """
    # Combine current question with recent chat history
    combined_text = question.lower()
    
    if chat_history:
        # Look at last 5 messages for topic context
        for msg in chat_history[-5:]:
            if msg.get("role") == "user":
                combined_text += " " + msg.get("content", "").lower()
    
    # Check for loan-related keywords
    if any(k in combined_text for k in (
        "loan", "emi", "home loan", "car loan", "personal loan", "property", 
        "mortgage", "credit", "borrow", "लोन", "होम लोन", "कार लोन"
    )):
        return "loan"
    
    # Check for investment-related keywords
    elif any(k in combined_text for k in (
        "investment", "sip", "mutual fund", "stocks", "shares", "portfolio", 
        "lumpsum", "ppf", "nps", "fd", "fixed deposit", "recurring", "equity",
        "निवेश", "म्यूचुअल फंड", "शेयर", "एफडी"
    )):
        return "investment"
    
    # Check for general finance keywords
    elif any(k in combined_text for k in (
        "finance", "money", "saving", "save", "budget", "income", "expense", 
        "tax", "gst", "pf", "salary", "retirement", "insurance", "term", 
        "ulip", "pension", "education", "medical", "फाइनेंस", "बचत", "टैक्स"
    )):
        return "finance"
    
    else:
        return "other"


def generate_otp(length: int = 6) -> str:
    """Generate a random OTP code."""
    return ''.join(random.choices(string.digits, k=length))


def translate_to_hindi_preserving_terms(text: str) -> str:
    """Translate English text to Hindi while preserving financial terms."""
    if not text.strip():
        return ""

    prompt = f"""
You are a Hindi finance assistant in a WhatsApp chat.
Convert the following English text into Hindi, but keep:
- Numbers, percentages (8.5%, 10%), ₹, $, ₹10 lakh, ₹50,000
- Terms: Home Loan, Personal Loan, EMI, Rate, Interest Rate, Processing Fee, Tenure, FD, SIP, Mutual Fund, SBI, HDFC, ICICI, Bank, Loan, Loan Amount, PPF

Example:
English: Home loan rate is 8.5% per year. Tenure is 20 years. Processing fee is 1% of loan amount.
Hindi: होम लोन की दर 8.5% प्रति वर्ष है। टेन्योर 20 साल तक है। प्रोसेसिंग फीस लोन अमाउंट का 1% है।

Now convert this:
{text}

Hindi:
"""
    try:
        response = openai_client.chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=500
        )
        result = response.choices[0].message.content.strip()
        if result.startswith("Hindi:"):
            result = result[len("Hindi:"):].strip()
        return result
    except Exception as e:
        logger.error(f"Translation failed: {e}")
        return "मुझे जवाब नहीं मिला। कृपया अपना सवाल फिर से पूछें या अधिक फाइलें अपलोड करें।"


def build_prompt(context: str, question: str, history: list[dict], has_relevant_context: bool = True) -> str:
    """Build the prompt for the LLM with context and history."""
    history_text = ""
    for msg in history[-4:]:
        role = msg["role"].capitalize()
        history_text += f"{role}: {msg['content']}\n"

    if has_relevant_context:
        # When we have relevant document context
        return f"""
You are a helpful finance assistant specializing in loans, investments, and financial services.

Conversation history (recent):
{history_text}

Document content:
{context}

User question:
{question}

Guidelines:
• Answer based on the document content when relevant to the user's question
• For casual conversation (greetings, thanks, personal questions), respond naturally and friendly
• If user says "I love you" or shows affection, politely acknowledge and redirect to how you can help with financial topics
• If asked about non-financial topics, politely explain you specialize in finance, loans, and investments
• Only use English in your answer (no Hindi at all)
• Keep numbers, %, ₹, loan terms, bank names, EMI, Tenure, Processing Fee, SBI, HDFC, ICICI, etc. in English
• The system will translate to Hindi if needed

Your response:
"""
    else:
        # When no relevant document context (casual conversation)
        return f"""
You are a helpful finance assistant specializing in loans, investments, and financial services.

Conversation history (recent):
{history_text}

User message:
{question}

Guidelines:
• Respond naturally and friendly to casual conversation
• If greeted, greet back warmly
• If thanked, acknowledge politely
• If user shows affection (like "I love you"), respond kindly and mention you're here to help with financial topics
• For questions outside finance, politely explain you specialize in loans, investments, and financial services
• Be conversational and helpful
• Only use English in your answer (no Hindi)
• The system will translate to Hindi if needed

Your response:
"""


def is_thanks_message(text: str) -> bool:
    """Check if message is a thanks/acknowledgment message."""
    text = text.strip().lower()
    thanks_phrases = (
        "thanks", "thank you", "thank a lot", "thanks a lot", "thnks", "thank you so much",
        "धन्यवाद", "धन्यवाद बहुत", "शुक्रिया", "थैंक यू", "थैंक यू सो मच", "शुक्रिया भाई", "thanks bro",
        "ok", "okay", "ठीक है", "theek hai", "theek", "acha", "achha", "accha", "shuru karo", "ok sir",
        "done", "hmesa", "karna", "samjha", "samajh aaya", "samajh gaya"
    )
    return any(phrase in text for phrase in thanks_phrases)


def ask_question(
    bot_id: str,
    chat_id: str,
    question: str,
    phone_number: str = "9999999999"
):
    """
    Main function to handle user questions through the RAG pipeline.
    
    Args:
        bot_id: Bot identifier
        chat_id: Chat identifier
        question: User's question
        phone_number: User's phone number
        
    Returns:
        Dictionary with 'answer' key containing the response
    """
    if not bot_id or not chat_id:
        raise ValueError(f"bot_id={bot_id}, chat_id={chat_id}. Both must be non-empty string.")
    
    question = question.strip()

    # Get current language and state
    lang = get_chat_language(chat_id, bot_id)
    current_state = get_conversation_state(chat_id, bot_id)
    msg = get_messages(lang)

    # --- 1. Greeting + language prompt ---
    if current_state == "greeting":
        language_prompt = (
            "Please choose your language:\n"
            "1. English\n"
            "2. Hindi"
        )
        reply = msg["greeting"] + "\n\n" + language_prompt
        
        # Save greeting message
        save_message(bot_id, chat_id, phone_number, "assistant", reply, lang)
        return {"answer": reply}

    # --- 2. Language choice ---
    if current_state == "waiting_language":
        # Save user's language choice
        save_message(bot_id, chat_id, phone_number, "user", question, lang)
        
        q = question.strip()
        if q == "1":
            lang = "en"
            set_chat_language(chat_id, bot_id, lang)
            msg_en = get_messages("en")
            response = msg_en["language_selected"] + "\n\n" + msg_en["ask_query"]
        elif q == "2":
            lang = "hi"
            set_chat_language(chat_id, bot_id, lang)
            msg_hi = get_messages("hi")
            response = msg_hi["language_selected"] + "\n\n" + msg_hi["ask_query"]
        else:
            language_prompt = (
                "Please choose language:\n"
                "1. English\n"
                "2. Hindi"
            )
            response = language_prompt
        
        # Save assistant response
        save_message(bot_id, chat_id, phone_number, "assistant", response, lang)
        return {"answer": response}

    # --- 3. Language switch anytime during 'asking' state ---
    if current_state == "asking":
        if question.strip() == "1":
            lang = "en"
            set_chat_language(chat_id, bot_id, lang)
            msg_en = get_messages("en")
            response = msg_en["language_selected"] + "\n\n" + msg_en["ask_query"]
            
            # Save user message and response
            save_message(bot_id, chat_id, phone_number, "user", question, lang)
            save_message(bot_id, chat_id, phone_number, "assistant", response, lang)
            return {"answer": response}
            
        elif question.strip() == "2":
            lang = "hi"
            set_chat_language(chat_id, bot_id, lang)
            msg_hi = get_messages("hi")
            response = msg_hi["language_selected"] + "\n\n" + msg_hi["ask_query"]
            
            # Save user message and response
            save_message(bot_id, chat_id, phone_number, "user", question, lang)
            save_message(bot_id, chat_id, phone_number, "assistant", response, lang)
            return {"answer": response}

    # --- 4. Save user message ---
    save_message(bot_id, chat_id, phone_number, "user", question, lang)

    # --- 5. Get chat history and detect topic ---
    history = get_chat_history(chat_id, bot_id, limit=10)
    topic = detect_topic(question, chat_history=history)
    save_lead(bot_id, chat_id, phone_number, language=lang, topic=topic)

    # --- 6. Appointment check ---
    q_lower = question.lower()
    appointment_keywords = (
        "appointment", "book appointment", "talk to executive", "call me", "callback",
        "talk to", "call now", "कॉल मी", "एपॉइंटमेंट", "अपॉइंटमेंट", "बुक एपॉइंटमेंट",
        "कॉल एक्जीक्यूटिव", "कॉल बात करनी है", "अगला कॉल"
    )
    
    if any(k in q_lower for k in appointment_keywords):
        otp = generate_otp(6)
        # Re-detect topic with full context for appointment
        appointment_topic = detect_topic(question, chat_history=history)
        save_appointment(bot_id, chat_id, phone_number, otp, language=lang, topic=appointment_topic)
        
        response = (
            msg["appointment_request"] + "\n" + 
            msg["otp_generated"].format(otp=otp) + "\n" + 
            msg["chat_closed"]
        )
        
        # Save assistant reply
        save_message(bot_id, chat_id, phone_number, "assistant", response, lang)
        return {"answer": response}

    # --- 7. Check for casual conversation first ---
    q_lower = question.lower()
    casual_keywords = (
        "hello", "hi", "hey", "good morning", "good evening", "good afternoon",
        "i love you", "love you", "you're great", "awesome", "cool",
        "how are you", "what's up", "sup", "yo",
        "haan", "हाँ", "ठीक", "okay", "ok"
    )
    
    is_casual = any(keyword in q_lower for keyword in casual_keywords)
    
    # --- 8. RAG with intelligent fallback ---
    if not collection_exists(bot_id):
        # No documents, but handle casual conversation
        if is_casual:
            try:
                prompt = build_prompt("", question, get_chat_history(chat_id, bot_id), has_relevant_context=False)
                response = openai_client.chat.completions.create(
                    model=LLM_MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.7
                )
                answer = response.choices[0].message.content.strip()
            except Exception as e:
                logger.error(f"LLM call failed: {e}")
                answer = msg["fallback"]
        else:
            answer = msg["fallback"]
        
        if lang.lower().startswith("hi"):
            try:
                answer = translate_to_hindi_preserving_terms(answer)
            except Exception as e:
                logger.error(f"Translation failed: {e}")
        
        save_message(bot_id, chat_id, phone_number, "assistant", answer, lang)
        return {"answer": answer}

    query_embeddings = embed_texts([question])
    if not query_embeddings:
        answer = msg["fallback"]
        save_message(bot_id, chat_id, phone_number, "assistant", answer, lang)
        return {"answer": answer}

    embedding = query_embeddings[0]
    results = search(bot_id, embedding, limit=16, score_threshold=0.05)

    # Check if we have relevant results or if it's casual conversation
    if not results or (is_casual and results[0].get("score", 0) < 0.3):
        # Handle casual conversation even without good document matches
        try:
            prompt = build_prompt("", question, get_chat_history(chat_id, bot_id), has_relevant_context=False)
            response = openai_client.chat.completions.create(
                model=LLM_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7
            )
            answer = response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            answer = msg["fallback"]
        
        if lang.lower().startswith("hi"):
            try:
                answer = translate_to_hindi_preserving_terms(answer)
            except Exception as e:
                logger.error(f"Translation failed: {e}")
        
        save_message(bot_id, chat_id, phone_number, "assistant", answer, lang)
        return {"answer": answer}

    # We have relevant document context
    context = "\n\n".join(r["text"] for r in results)
    history = get_chat_history(chat_id, bot_id)
    prompt = build_prompt(context, question, history, has_relevant_context=True)
    answer = msg["fallback"]

    try:
        response = openai_client.chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.9
        )
        answer = response.choices[0].message.content.strip()
    except Exception as e:
        logger.error(f"LLM call failed: {e}")

    # Translate to Hindi if needed
    if lang.lower().startswith("hi"):
        try:
            answer = translate_to_hindi_preserving_terms(answer)
        except Exception as e:
            logger.error(f"Translation failed: {e}")

    # Save final answer
    save_message(bot_id, chat_id, phone_number, "assistant", answer, lang)

    return {"answer": answer}