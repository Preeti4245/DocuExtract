from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from datetime import datetime
import jwt
from functools import wraps
import uuid
import json

# ================= FLASK APP =================
app = Flask(__name__)
CORS(app)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'your-secret-key')

# ================= CONFIG =================
DB_PATH = 'docuextract.db'
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg'}

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# ================= DATABASE =================
def init_db():
    """Initialize SQLite database with required tables"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    ''')
    
    # Documents table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS documents (
            document_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            filepath TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            status TEXT DEFAULT 'uploaded',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            extraction_id TEXT,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    ''')
    
    # Extractions table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS extractions (
            extraction_id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            extracted_data TEXT NOT NULL,
            confidence_score REAL DEFAULT 0,
            processing_time REAL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (document_id) REFERENCES documents(document_id)
        )
    ''')
    
    conn.commit()
    conn.close()

init_db()

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def dict_from_row(row):
    return dict(row) if row else None

# ================= HELPERS =================
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        if not token:
            return jsonify({'message': 'Token is missing!'}), 401
        try:
            token = token.split(' ')[1] if ' ' in token else token
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            current_user_id = data['user_id']
        except:
            return jsonify({'message': 'Token is invalid!'}), 401
        return f(current_user_id, *args, **kwargs)
    return decorated

# ================= AUTH ROUTES =================
@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.json
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({'message': 'Email and password required'}), 400
    user_id = str(uuid.uuid4())
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            'INSERT INTO users (user_id, email, password, created_at) VALUES (?, ?, ?, ?)',
            (user_id, data['email'], generate_password_hash(data['password']), datetime.utcnow().isoformat())
        )
        conn.commit()
        conn.close()
        token = jwt.encode({'user_id': user_id, 'email': data['email']}, app.config['SECRET_KEY'], algorithm='HS256')
        return jsonify({'message': 'User registered', 'user_id': user_id, 'token': token}), 201
    except sqlite3.IntegrityError:
        return jsonify({'message': 'Email already exists'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.json
    if not data or not data.get('email') or not data.get('password'):
        return jsonify({'message': 'Email and password required'}), 400
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE email = ?', (data['email'],))
        user = cursor.fetchone()
        conn.close()
        if not user:
            return jsonify({'message': 'User not found'}), 404
        user_dict = dict_from_row(user)
        if check_password_hash(user_dict['password'], data['password']):
            token = jwt.encode({'user_id': user_dict['user_id'], 'email': user_dict['email']},
                               app.config['SECRET_KEY'], algorithm='HS256')
            return jsonify({'message': 'Login successful', 'token': token, 'user_id': user_dict['user_id']}), 200
        else:
            return jsonify({'message': 'Invalid credentials'}), 401
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ================= DOCUMENT UPLOAD =================
@app.route('/api/documents/upload', methods=['POST'])
@token_required
def upload_document(current_user_id):
    if 'file' not in request.files:
        return jsonify({'message': 'No file provided'}), 400
    file = request.files['file']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'message': 'Invalid file'}), 400
    try:
        document_id = str(uuid.uuid4())
        filename = f"{document_id}_{file.filename}"
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            '''INSERT INTO documents (document_id, user_id, filename, filepath, file_size, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            (document_id, current_user_id, file.filename, filepath, os.path.getsize(filepath),
             'uploaded', datetime.utcnow().isoformat(), datetime.utcnow().isoformat())
        )
        conn.commit()
        conn.close()
        return jsonify({'message': 'Document uploaded', 'document_id': document_id, 'filename': file.filename}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ================= DOCUMENT STATUS =================
@app.route('/api/documents/status', methods=['GET'])
@token_required
def all_documents_status(current_user_id):
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM documents WHERE user_id = ? ORDER BY created_at DESC', (current_user_id,))
        docs = cursor.fetchall()
        conn.close()
        return jsonify({'total_documents': len(docs), 'documents': [dict_from_row(d) for d in docs]}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ================= SAVE EXTRACTION =================
@app.route('/api/extractions/<document_id>', methods=['POST'])
def save_extraction(document_id):
    data = request.json
    extraction_id = str(uuid.uuid4())
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            '''INSERT INTO extractions (extraction_id, document_id, extracted_data, confidence_score, processing_time, created_at)
               VALUES (?, ?, ?, ?, ?, ?)''',
            (extraction_id, document_id, json.dumps(data.get('extracted_data', {})),
             data.get('confidence_score', 0.0), data.get('processing_time', 0.0), datetime.utcnow().isoformat())
        )
        cursor.execute(
            'UPDATE documents SET status = ?, updated_at = ?, extraction_id = ? WHERE document_id = ?',
            ('completed', datetime.utcnow().isoformat(), extraction_id, document_id)
        )
        conn.commit()
        conn.close()
        return jsonify({'message': 'Extraction saved', 'extraction_id': extraction_id}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/extractions/<extraction_id>', methods=['GET'])
@token_required
def get_extraction(current_user_id, extraction_id):
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM extractions WHERE extraction_id = ?', (extraction_id,))
        ext = cursor.fetchone()
        if not ext:
            conn.close()
            return jsonify({'message': 'Extraction not found'}), 404
        ext_dict = dict_from_row(ext)
        ext_dict['extracted_data'] = json.loads(ext_dict['extracted_data'])
        cursor.execute('SELECT user_id FROM documents WHERE document_id = ?', (ext_dict['document_id'],))
        doc = cursor.fetchone()
        conn.close()
        if not doc or dict_from_row(doc)['user_id'] != current_user_id:
            return jsonify({'message': 'Unauthorized'}), 403
        return jsonify(ext_dict), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ================= DASHBOARD STATS =================
@app.route('/api/stats', methods=['GET'])
@token_required
def stats(current_user_id):
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM documents WHERE user_id = ?', (current_user_id,))
        docs = cursor.fetchall()
        conn.close()
        doc_list = [dict_from_row(d) for d in docs]
        total = len(doc_list)
        completed = len([d for d in doc_list if d['status'] == 'completed'])
        failed = len([d for d in doc_list if d['status'] == 'failed'])
        processing = len([d for d in doc_list if d['status'] == 'processing'])
        success_rate = f"{(completed/total*100):.1f}%" if total > 0 else "0%"
        return jsonify({'total_documents': total, 'completed': completed, 'processing': processing, 'failed': failed, 'success_rate': success_rate}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ================= HEALTH CHECK =================
@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({'status': 'Flask backend (SQLite) running'}), 200

# ================= RUN SERVER =================
if __name__ == '__main__':
    print("🚀 DocuExtract Backend (SQLite) starting...")
    app.run(debug=True, host='0.0.0.0', port=5000)