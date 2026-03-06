import streamlit as st
import requests
import pandas as pd
import time

API_URL = "http://127.0.0.1:5000/api"

st.set_page_config(page_title="DocuExtract", layout="wide", page_icon="📄")

for key in ["token", "user_id"]:
    if key not in st.session_state:
        st.session_state[key] = None


def get_headers():
    return {"Authorization": f"Bearer {st.session_state.token}"}


def login():
    st.title("📄 DocuExtract")
    st.markdown("#### Intelligent Document Processing Pipeline")
    st.divider()

    tab1, tab2 = st.tabs(["🔐 Login", "📝 Register"])

    with tab1:
        st.subheader("Login to your account")
        email    = st.text_input("Email", key="login_email")
        password = st.text_input("Password", type="password", key="login_password")

        if st.button("Login", use_container_width=True):
            if not email or not password:
                st.error("Please enter email and password")
                return
            try:
                res = requests.post(
                    f"{API_URL}/auth/login",
                    json={"email": email, "password": password},
                    timeout=5
                )
                if res.status_code == 200:
                    data = res.json()
                    st.session_state.token   = data["token"]
                    st.session_state.user_id = data["user_id"]
                    st.success("Login successful ✅")
                    st.rerun()
                else:
                    st.error(f"Login failed: {res.json().get('error', res.text)}")
            except requests.exceptions.ConnectionError:
                st.error("❌ Cannot connect to backend. Make sure backend.py is running on port 5000.")

    with tab2:
        st.subheader("Create a new account")
        reg_email    = st.text_input("Email",            key="reg_email")
        reg_password = st.text_input("Password",         type="password", key="reg_password")
        reg_confirm  = st.text_input("Confirm Password", type="password", key="reg_confirm")

        if st.button("Register", use_container_width=True):
            if not reg_email or not reg_password:
                st.error("Please fill all fields")
                return
            if reg_password != reg_confirm:
                st.error("Passwords do not match")
                return
            try:
                res = requests.post(
                    f"{API_URL}/auth/register",
                    json={"email": reg_email, "password": reg_password},
                    timeout=5
                )
                if res.status_code == 201:
                    st.success("✅ Registered successfully! Please login.")
                else:
                    st.error(f"Registration failed: {res.json().get('error', res.text)}")
            except requests.exceptions.ConnectionError:
                st.error("❌ Cannot connect to backend. Make sure backend.py is running on port 5000.")


def dashboard():
    st.title("📊 DocuExtract Dashboard")

    # UPLOAD
    st.subheader("📤 Upload Document")
    file = st.file_uploader("Choose a file", type=["pdf", "png", "jpg", "jpeg"])

    if file:
        if st.button("⬆ Upload", use_container_width=True):
            with st.spinner("Uploading..."):
                try:
                    res = requests.post(
                        f"{API_URL}/documents/upload",
                        headers=get_headers(),
                        files={"file": (file.name, file, file.type)},
                        timeout=30
                    )
                    if res.status_code in [200, 201]:
                        st.success("✅ File uploaded successfully")
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error(f"Upload failed: {res.text}")
                except Exception as e:
                    st.error(f"Error: {e}")

    st.divider()

    # DOCUMENT LIST
    st.subheader("📄 Upload History")

    try:
        res = requests.get(f"{API_URL}/documents", headers=get_headers(), timeout=10)
        if res.status_code == 401:
            st.warning("Session expired. Please login again.")
            st.session_state.token = None
            st.rerun()
            return
        if res.status_code != 200:
            st.error(f"Failed to fetch documents: {res.text}")
            return
        docs = res.json()
    except requests.exceptions.ConnectionError:
        st.error("❌ Backend not reachable. Make sure backend.py is running.")
        return
    except Exception as e:
        st.error(f"Error: {e}")
        return

    if not docs:
        st.info("No documents uploaded yet.")
    else:
        df = pd.DataFrame(docs)
        display_cols = [c for c in ["filename", "status", "created_at", "processed_at"] if c in df.columns]
        st.dataframe(df[display_cols], use_container_width=True)

        st.divider()
        st.subheader("⚙ Document Processing")

        processing_found = False

        for doc in docs:
            filename = doc.get("filename", "Unknown")
            status   = doc.get("status", "")
            doc_id   = doc.get("document_id")

            st.markdown(f"**📄 {filename}** — `{status.upper()}`")

            if status == "uploaded":
                st.info("🟡 Ready for processing")
                if st.button("▶ Process Document", key=f"process_{doc_id}", use_container_width=True):
                    with st.spinner("Extracting text..."):
                        try:
                            res = requests.post(
                                f"{API_URL}/extractions/{doc_id}",
                                headers=get_headers(),
                                timeout=120
                            )
                            if res.status_code == 200:
                                st.success("✅ Extraction complete!")
                                time.sleep(1)
                                st.rerun()
                            else:
                                st.error(f"Extraction failed: {res.text}")
                        except Exception as e:
                            st.error(f"Error: {e}")

            elif status == "processing":
                processing_found = True
                st.warning("⏳ Processing in progress...")

            elif status == "completed":
                st.success("✅ Extraction completed")
                if st.button("👁 View Extracted Data", key=f"view_{doc_id}", use_container_width=True):
                    try:
                        ext = requests.get(
                            f"{API_URL}/extractions/{doc_id}",
                            headers=get_headers(),
                            timeout=10
                        )
                        if ext.status_code == 200:
                            data = ext.json()
                            if data:
                                extracted = data[0].get("data", {})
                                st.subheader("📑 Extracted Data")
                                for k, v in extracted.items():
                                    st.write(f"**{k}:** {v}")
                                st.subheader("📝 Raw Text")
                                st.text(data[0].get("extracted_text", ""))
                            else:
                                st.warning("No extraction data found")
                        else:
                            st.error(ext.text)
                    except Exception as e:
                        st.error(f"Error: {e}")

            elif status == "failed":
                st.error("❌ Extraction failed")
                if st.button("🔄 Retry", key=f"retry_{doc_id}"):
                    requests.post(
                        f"{API_URL}/extractions/{doc_id}",
                        headers=get_headers(),
                        timeout=120
                    )
                    st.rerun()

            elif status == "PROCESSED":
                st.success("✅ Processed via Lambda")
                extracted_text = doc.get("extracted_text", "")
                if extracted_text:
                    st.subheader("📝 Extracted Text")
                    st.text(extracted_text)

            st.divider()

        if processing_found:
            st.info("🔄 Auto-refreshing in 3 seconds...")
            time.sleep(3)
            st.rerun()

    if st.button("🚪 Logout"):
        st.session_state.token   = None
        st.session_state.user_id = None
        st.rerun()


if st.session_state.token:
    dashboard()
else:
    login()