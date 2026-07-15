# CampusGuide 🎓
### AI-Powered College Admission Assistant
> Built with Python Flask · IBM Granite (Watsonx.ai) · ChromaDB · Bootstrap 5

---

## Overview

**CampusGuide** is a production-ready, Retrieval-Augmented Generation (RAG) chatbot that answers
student admission queries using only your official college documents. It never hallucinates — every
answer is grounded in the PDFs you upload.

```
Student asks question
       ↓
ChromaDB semantic search (Sentence Transformers)
       ↓
Top-K relevant document chunks retrieved
       ↓
IBM Granite (Watsonx.ai) generates answer from context
       ↓
Accurate, sourced answer displayed to student
```

---

## Features

| Category | Details |
|---|---|
| **AI Model** | IBM Granite 13B Chat v2 via Watsonx.ai |
| **Vector DB** | ChromaDB with cosine similarity search |
| **Embeddings** | Sentence Transformers (`all-MiniLM-L6-v2`) |
| **PDF Ingestion** | pdfplumber + PyPDF2 with smart chunking |
| **Languages** | English, Hindi, Marathi |
| **Voice** | Speech-to-text input + text-to-speech output |
| **Dark Mode** | Full dark/light toggle, persisted in localStorage |
| **Admin Panel** | Upload, delete, rebuild, stats, AI test |
| **Security** | `.env` secrets, bcrypt auth, session management |
| **Deployment** | Gunicorn-ready, works on IBM Cloud, Heroku, Docker |

---

## Project Structure

```
CampusGuide/
├── app.py                    # Flask application & all routes
├── config.py                 # ★ Customise assistant here
├── requirements.txt
├── .env.example              # Copy to .env and fill credentials
├── README.md
├── DEPLOYMENT.md
│
├── utils/
│   ├── __init__.py
│   ├── pdf_processor.py      # PDF extraction & chunking
│   ├── vector_store.py       # ChromaDB wrapper
│   ├── watsonx_client.py     # IBM Granite inference
│   └── auth.py               # Admin authentication
│
├── templates/
│   ├── index.html            # Landing page
│   ├── chat.html             # Chat page
│   ├── admin.html            # Admin dashboard
│   ├── login.html            # Admin login
│   └── 404.html              # Error page
│
├── static/
│   ├── css/style.css         # All styles (landing, chat, admin, dark mode)
│   ├── js/main.js            # Landing page JS
│   ├── js/chat.js            # Chat page JS (voice, dark mode, download…)
│   ├── js/admin.js           # Admin dashboard JS
│   └── images/logo.png       # ← Place your college logo here
│
├── uploads/                  # Uploaded PDFs (auto-created)
├── chroma_db/                # ChromaDB vector store (auto-created)
└── logs/                     # Application logs (auto-created)
```

---

## Quick Start

### 1. Clone / download the project

```bash
cd CampusGuide
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and fill in:

```env
IBM_API_KEY=your_ibm_api_key_here
PROJECT_ID=your_watsonx_project_id_here
MODEL_NAME=ibm/granite-13b-chat-v2
WATSONX_URL=https://us-south.ml.cloud.ibm.com
FLASK_SECRET_KEY=some-long-random-string
ADMIN_USERNAME=admin
ADMIN_PASSWORD=YourSecurePassword
```

### 5. (Optional) Add your college logo

Place a `logo.png` in `static/images/logo.png`.

### 6. Run the development server

```bash
python app.py
```

Open [http://localhost:5000](http://localhost:5000) in your browser.

---

## Getting IBM Cloud Lite Credentials

1. Sign up at [cloud.ibm.com](https://cloud.ibm.com) (free Lite account).
2. Create a **Watson Machine Learning** service instance.
3. In Watsonx.ai Studio, create a **Project**.
4. Go to **Manage → General → Project ID** — copy it.
5. In IBM Cloud → Manage → Access (IAM) → API Keys → Create an API key.
6. Paste both into your `.env`.

---

## Customising the Assistant

Open **`config.py`** and edit:

```python
ASSISTANT_CONFIG = {
    "assistant_name": "CampusGuide",      # Name shown in UI
    "college_name":   "Your College",     # College name
    "greeting_message": "Hello! ...",     # First message
}

RESPONSE_CONFIG = {
    "tone":             "friendly",       # formal | friendly | concise
    "style":            "detailed",       # detailed | concise | bullet_points
    "default_language": "english",        # english | hindi | marathi
    "max_tokens":       800,
    "temperature":      0.3,
}

SAFETY_RULES = [
    "Only answer using the provided college documents.",
    # Add or edit rules here
]

QUICK_QUESTIONS = [
    "What is the admission process?",
    # Add up to 10 quick questions
]
```

---

## Admin Panel

| URL | Description |
|---|---|
| `/admin/login` | Admin login |
| `/admin/dashboard` | Overview, stats, quick actions |
| Upload tab | Drag-and-drop PDF upload with category tagging |
| Documents tab | View all indexed documents, delete individual files |
| AI Settings tab | View config, test IBM connection, rebuild KB |

Default credentials (change in `.env`):
- Username: `admin`
- Password: `Admin@123`

---

## Supported Document Types

Upload any of these as PDF:

- Admission Brochure
- Prospectus
- Fee Structure
- Scholarship Details
- Hostel Information
- Placement Reports
- Academic Calendar
- Course Details
- Faculty Details
- FAQ Documents

---

## API Endpoints

| Method | URL | Description |
|---|---|---|
| `POST` | `/api/chat` | Send question, get AI answer |
| `GET` | `/api/suggestions` | Get quick question list |
| `GET` | `/api/history` | Get session chat history |
| `POST` | `/api/clear-history` | Clear session history |
| `POST` | `/admin/upload` | Upload PDF (admin) |
| `POST` | `/admin/delete` | Delete document (admin) |
| `POST` | `/admin/rebuild` | Rebuild entire knowledge base (admin) |
| `GET` | `/admin/stats` | Get collection statistics (admin) |
| `GET` | `/admin/test-ai` | Test IBM Watsonx.ai connection (admin) |

---

## License

MIT — free to use, modify, and deploy.
