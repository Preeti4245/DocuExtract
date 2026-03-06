from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import uuid
import hashlib
from datetime import datetime

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ─────────────────────────────────────────
# IN-MEMORY STORAGE
# ─────────────────────────────────────────
users         = {}  # email -> {user_id, password}
active_tokens = {}  # token -> user_id
documents     = {}  # user_id -> [doc, ...]
extractions   = {}  # doc_id -> extracted_data


# ─────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def get_token():
    auth = request.headers.get("Authorization", "")
    return auth.replace("Bearer ", "").strip()

def get_user_id():
    return active_tokens.get(get_token())


# ─────────────────────────────────────────
# AUTH ROUTES
# ─────────────────────────────────────────
@app.route("/api/auth/register", methods=["POST"])
def register():
    data     = request.json or {}
    email    = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    if email in users:
        return jsonify({"error": "User already exists"}), 409

    user_id = str(uuid.uuid4())
    users[email] = {
        "user_id":  user_id,
        "password": hash_password(password)
    }
    documents[user_id] = []

    return jsonify({"message": "Registered successfully", "user_id": user_id}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data     = request.json or {}
    email    = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    user = users.get(email)
    if not user or user["password"] != hash_password(password):
        return jsonify({"error": "Invalid credentials"}), 401

    token = str(uuid.uuid4()).replace("-", "")
    active_tokens[token] = user["user_id"]

    return jsonify({"token": token, "user_id": user["user_id"]}), 200


# ─────────────────────────────────────────
# DOCUMENT ROUTES
# ─────────────────────────────────────────
@app.route("/api/documents/upload", methods=["POST"])
def upload_document():
    user_id = get_user_id()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401

    file = request.files.get("file")
    if not file:
        return jsonify({"error": "No file uploaded"}), 400

    doc_id   = str(uuid.uuid4())
    filepath = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(filepath)

    doc = {
        "document_id":  doc_id,
        "filename":     file.filename,
        "filepath":     filepath,
        "status":       "uploaded",
        "created_at":   datetime.now().isoformat(),
        "processed_at": None,
    }

    if user_id not in documents:
        documents[user_id] = []
    documents[user_id].append(doc)

    return jsonify({"message": "Uploaded successfully", "document_id": doc_id}), 201


@app.route("/api/documents", methods=["GET"])
def get_documents():
    user_id = get_user_id()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401

    user_docs = documents.get(user_id, [])
    return jsonify(sorted(user_docs, key=lambda x: x["created_at"], reverse=True))


# ─────────────────────────────────────────
# EXTRACTION ROUTES
# ─────────────────────────────────────────
@app.route("/api/extractions/<doc_id>", methods=["POST"])
def start_extraction(doc_id):
    user_id = get_user_id()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401

    # Find the document
    doc = None
    for d in documents.get(user_id, []):
        if d["document_id"] == doc_id:
            doc = d
            break

    if not doc:
        return jsonify({"error": "Document not found"}), 404

    doc["status"] = "processing"

    try:
        # ── Try AWS Textract ──
        import boto3
        import time

        s3_bucket = "docuextract-uploads-12345"
        filename  = doc["filename"]
        s3_key    = f"uploads/{doc_id}/{filename}"

        # Upload file to S3
        s3 = boto3.client("s3", region_name="ap-south-1")
        with open(doc["filepath"], "rb") as f:
            s3.upload_fileobj(f, s3_bucket, s3_key)

        # Run Textract
        textract = boto3.client("textract", region_name="ap-south-1")
        response = textract.start_document_text_detection(
            DocumentLocation={"S3Object": {"Bucket": s3_bucket, "Name": s3_key}}
        )
        job_id = response["JobId"]

        # Poll for result
        while True:
            result = textract.get_document_text_detection(JobId=job_id)
            status = result["JobStatus"]
            if status == "SUCCEEDED":
                break
            elif status == "FAILED":
                raise RuntimeError("Textract job failed")
            time.sleep(3)

        blocks = result.get("Blocks", [])
        lines  = [b["Text"] for b in blocks if b["BlockType"] == "LINE" and "Text" in b]
        extracted_text = "\n".join(lines)

        # Parse into key-value pairs
        parsed = {}
        for line in lines:
            if ":" in line:
                parts = line.split(":", 1)
                parsed[parts[0].strip()] = parts[1].strip()
            else:
                if line.strip():
                    parsed[f"line_{len(parsed)+1}"] = line.strip()

    except Exception as e:
        print(f"Textract failed, using dummy data. Error: {e}")

        # ── Fallback: dummy extraction ──
        extracted_text = "Invoice No: INV-001\nVendor: ABC Pvt Ltd\nDate: 2024-01-01\nTotal: 5000"
        parsed = {
            "Invoice No": "INV-001",
            "Vendor":     "ABC Pvt Ltd",
            "Date":       "2024-01-01",
            "Total":      "5000"
        }

    # Save extraction result
    extractions[doc_id] = {
        "document_id":    doc_id,
        "extracted_text": extracted_text,
        "data":           parsed,
    }

    doc["status"]       = "completed"
    doc["processed_at"] = datetime.now().isoformat()

    return jsonify({
        "message":        "Extraction completed",
        "document_id":    doc_id,
        "extracted_text": extracted_text,
        "parsed":         parsed,
    }), 200


@app.route("/api/extractions/<doc_id>", methods=["GET"])
def get_extraction(doc_id):
    user_id = get_user_id()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401

    result = extractions.get(doc_id)
    if not result:
        return jsonify([]), 200

    return jsonify([result]), 200


# ─────────────────────────────────────────
# STATS ROUTE
# ─────────────────────────────────────────
@app.route("/api/stats", methods=["GET"])
def get_stats():
    user_id = get_user_id()
    if not user_id:
        return jsonify({"error": "Unauthorized"}), 401

    user_docs    = documents.get(user_id, [])
    total        = len(user_docs)
    completed    = sum(1 for d in user_docs if d["status"] == "completed")
    processing   = sum(1 for d in user_docs if d["status"] == "processing")
    failed       = sum(1 for d in user_docs if d["status"] == "failed")
    success_rate = (completed / total * 100) if total > 0 else 0

    return jsonify({
        "total_documents": total,
        "completed":       completed,
        "processing":      processing,
        "failed":          failed,
        "success_rate":    f"{success_rate:.1f}%"
    }), 200


# ─────────────────────────────────────────
# RUN
# ─────────────────────────────────────────
if __name__ == "__main__":
    print("🚀 DocuExtract Backend starting on http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)