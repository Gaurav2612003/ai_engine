import streamlit as st
import requests
import uuid

API_BASE = "http://localhost:8000/api"

st.set_page_config(page_title="AI Engine Dashboard", layout="centered")
st.title("AI RAG Engine")



if "chat_id" not in st.session_state:
    st.session_state.chat_id = str(uuid.uuid4())

bot_id = st.text_input("Bot ID", value="test_bot")
MAX_UPLOAD_MB = 50
uploaded_files = st.file_uploader(f"Upload PDF file)", type=["pdf"], accept_multiple_files=True)


if st.button("Upload & Ingest") and uploaded_files:
    for uploaded_file in uploaded_files:
        try:
            file_bytes = uploaded_file.read()  # safest

            response = requests.post(
                f"{API_BASE}/ingest",
                files={
                    "file": (uploaded_file.name, file_bytes, "application/pdf")
                },
                data={"bot_id": bot_id}
            )

            if response.status_code == 200:
                st.success(f"Uploaded: {uploaded_file.name}")
            else:
                st.error(f"Upload failed: {uploaded_file.name}")
        except Exception as e:
            st.error(f"Error uploading {uploaded_file.name}: {e}")


# Ask question
question = st.text_area("Ask a question")

if st.button("Ask AI") and question.strip():
    with st.spinner("Thinking... "):
        try:
            r = requests.post(f"{API_BASE}/ask", json={
                "bot_id": bot_id,
                "chat_id": st.session_state.chat_id,
                "question": question
            })
            # Try to parse JSON
            data = r.json()
            answer = data.get("answer", "There is no data")
        except Exception as e:
            st.error(f"Error getting answer: {e}")
            answer = "There is no data"

        st.markdown(f" {answer}")


# chat_download 

st.markdown("Export Chat Data")
download_url = f"{API_BASE}/download/chat-memory"

st.markdown(
    f"""
    <a href="{download_url}" target="_blank">
        <button style="
            padding:10px;
            background-color:#4CAF50;
            color:white;
            border:none;
            border-radius:5px;
            cursor:pointer;
        ">
        Download chat
        </button>
    </a>
    """,
    unsafe_allow_html=True
)

st.caption(f"Bot ID: {bot_id} ")
#| Chat ID: {st.session_state.chat_id}





#################################

st.markdown("---")
st.header("Delete Uploaded PDFs")

# Fetch bot collections from backend
try:
    res = requests.get(f"{API_BASE}/collections")
    bot_list = res.json().get("collections", [])
except Exception as e:
    st.error(f"Error fetching bots: {e}")
    bot_list = []

if bot_list:
    bot_id_to_delete = st.selectbox("Select Bot", bot_list)
else:
    st.info("No bots available yet.")
    bot_id_to_delete = None



# Fetch PDFs for selected bot
pdf_list = []
if bot_id_to_delete:
    try:
        res = requests.get(
            f"{API_BASE}/pdfs",
            params={"bot_id": bot_id_to_delete}
        )
        pdf_list = res.json().get("pdfs", [])
    except Exception as e:
        st.error(f"Error fetching PDFs: {e}")

if pdf_list:
    pdf_to_delete = st.selectbox("Select PDF to delete", pdf_list)

    if st.button("Delete PDF"):
        try:
            r = requests.post(
                f"{API_BASE}/delete_pdf",
                params={
                    "bot_id": bot_id_to_delete,
                    "pdf_name": pdf_to_delete
                }
            )

            if r.status_code == 200:
                st.session_state.delete_success = (
                    f"PDF deleted successfully!\n\n"
                    f"File:`{pdf_to_delete}`\n"
                    f"Bot:`{bot_id_to_delete}`"
                )

                st.rerun()

            else:
                st.error(f"Failed to delete PDF: {r.text}")

        except Exception as e:
            st.error(f"Error deleting PDF: {e}")

else:
    if bot_id_to_delete:
        st.info("No PDFs uploaded for this bot yet.")


