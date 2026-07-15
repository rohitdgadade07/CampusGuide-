# CampusGuide — Deployment Guide

This guide covers deploying CampusGuide to multiple platforms.

---

## Option 1: Local / On-Premises (Production)

### Using Gunicorn (Linux / macOS)

```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:8000 app:app
```

### Using Waitress (Windows)

```bash
pip install waitress
python -c "from waitress import serve; from app import app; serve(app, host='0.0.0.0', port=8000)"
```

---

## Option 2: Docker

### Dockerfile

Create a `Dockerfile` in the project root:

```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p uploads chroma_db logs static/images

EXPOSE 8000
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:8000", "--timeout", "120", "app:app"]
```

### Build and run

```bash
docker build -t campusguide .
docker run -p 8000:8000 --env-file .env campusguide
```

---

## Option 3: IBM Cloud Code Engine

1. Push your image to IBM Container Registry:
   ```bash
   ibmcloud login
   ibmcloud cr region-set us-south
   ibmcloud cr namespace-add campusguide
   docker tag campusguide us.icr.io/campusguide/app:latest
   docker push us.icr.io/campusguide/app:latest
   ```

2. Create a Code Engine project and deploy:
   ```bash
   ibmcloud ce project create --name campusguide-proj
   ibmcloud ce project select --name campusguide-proj
   ibmcloud ce application create \
     --name campusguide \
     --image us.icr.io/campusguide/app:latest \
     --port 8000 \
     --env IBM_API_KEY=<your-key> \
     --env PROJECT_ID=<your-project-id> \
     --env FLASK_SECRET_KEY=<secret>
   ```

---

## Option 4: Heroku

1. Install [Heroku CLI](https://devcenter.heroku.com/articles/heroku-cli).
2. Create `Procfile`:
   ```
   web: gunicorn app:app --timeout 120
   ```
3. Deploy:
   ```bash
   heroku create campusguide-app
   heroku config:set IBM_API_KEY=... PROJECT_ID=... FLASK_SECRET_KEY=...
   git push heroku main
   ```

---

## Environment Variables Reference

| Variable | Required | Description |
|---|---|---|
| `IBM_API_KEY` | ✅ | IBM Cloud API key |
| `PROJECT_ID` | ✅ | Watsonx.ai project ID |
| `MODEL_NAME` | ✅ | `ibm/granite-13b-chat-v2` |
| `WATSONX_URL` | ✅ | `https://us-south.ml.cloud.ibm.com` |
| `FLASK_SECRET_KEY` | ✅ | Random string ≥ 32 chars |
| `ADMIN_USERNAME` | ✅ | Admin login username |
| `ADMIN_PASSWORD` | ✅ | Admin login password |
| `CHROMA_DB_PATH` | optional | Default: `./chroma_db` |
| `UPLOAD_FOLDER` | optional | Default: `./uploads` |
| `MAX_CONTENT_LENGTH_MB` | optional | Default: `50` |
| `SESSION_LIFETIME_HOURS` | optional | Default: `24` |

---

## Production Security Checklist

- [ ] Change `ADMIN_PASSWORD` from the default `Admin@123`
- [ ] Set a long random `FLASK_SECRET_KEY` (use `python -c "import secrets; print(secrets.token_hex(32))"`)
- [ ] Set `FLASK_DEBUG=False`
- [ ] Never commit `.env` to version control (it's in `.gitignore`)
- [ ] Use HTTPS (configure via reverse proxy — nginx or Caddy)
- [ ] Restrict admin route to trusted IPs via nginx if needed
- [ ] Rotate IBM API keys periodically

---

## nginx Reverse Proxy (optional)

```nginx
server {
    listen 80;
    server_name yourdomain.com;

    location / {
        proxy_pass         http://127.0.0.1:8000;
        proxy_set_header   Host $host;
        proxy_set_header   X-Real-IP $remote_addr;
        proxy_read_timeout 120s;
        client_max_body_size 55M;
    }
}
```

---

## Persistent Storage Notes

- `chroma_db/` — stores all vector embeddings. **Back this up** before rebuilding.
- `uploads/` — original PDF files. Used for rebuilding the knowledge base.
- `logs/campusguide.log` — rotating application log.

For cloud deployments, mount these as persistent volumes or object storage.

---

## Scaling Tips

- `gunicorn -w 4` — use CPU cores × 2 + 1 workers.
- ChromaDB is local by default; for multi-instance deployments, use a shared network volume.
- The embedding model loads once per worker — larger worker counts increase RAM usage.
  On IBM Cloud Lite (256 MB), use `-w 1` or `-w 2`.
