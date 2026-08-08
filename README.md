# Human Answer API

A tiny API where clients submit questions, you answer them manually in a private browser dashboard, and clients poll for the completed answer.

## 1. Install

Python 3.10+ is recommended.

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS/Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

## 2. Set secrets

### Windows PowerShell

```powershell
$env:API_KEY="make-this-a-long-random-value"
$env:ADMIN_USERNAME="admin"
$env:ADMIN_PASSWORD="make-this-a-different-long-random-value"
```

### macOS/Linux

```bash
export API_KEY="make-this-a-long-random-value"
export ADMIN_USERNAME="admin"
export ADMIN_PASSWORD="make-this-a-different-long-random-value"
```

If you skip this, development defaults are used. Do **not** expose those defaults to the internet.

## 3. Run locally

```bash
uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

Open:

- API docs: `http://127.0.0.1:8000/docs`
- Your private answering dashboard: `http://127.0.0.1:8000/admin`

Your browser will ask for the admin username and password.

## 4. Submit a question

```bash
curl -X POST "http://127.0.0.1:8000/v1/questions" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_API_KEY" \
  -d '{"question":"What is 1+1?"}'
```

Example response:

```json
{
  "id": "q_...",
  "status": "pending",
  "created_at": "...",
  "check_url": "/v1/questions/q_..."
}
```

## 5. Answer it yourself

Open `/admin`, find the pending question, type your answer, then click **Save answer**.

## 6. Client checks the result

```bash
curl "http://127.0.0.1:8000/v1/questions/q_YOUR_ID" \
  -H "X-API-Key: YOUR_API_KEY"
```

Before you answer:

```json
{
  "id": "q_...",
  "status": "pending",
  "question": "What is 1+1?",
  "context": null,
  "client_reference": null,
  "answer": null,
  "created_at": "...",
  "answered_at": null
}
```

After you answer:

```json
{
  "id": "q_...",
  "status": "completed",
  "question": "What is 1+1?",
  "context": null,
  "client_reference": null,
  "answer": "2",
  "created_at": "...",
  "answered_at": "..."
}
```

## Base URL

Locally, your base URL is:

```text
http://127.0.0.1:8000
```

After deployment it can become, for example:

```text
https://api.yourdomain.com
```

Then clients call:

```text
POST https://api.yourdomain.com/v1/questions
GET  https://api.yourdomain.com/v1/questions/{question_id}
```

## Important before putting it on the public internet

- Replace both development secrets.
- Use HTTPS.
- Add rate limiting if untrusted users can call it.
- Back up the SQLite database.
- For larger traffic, move from SQLite to a managed database such as PostgreSQL.
