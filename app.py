import html
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Form, Header, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DB_PATH", APP_DIR / "questions.db"))
API_KEY = os.getenv("API_KEY", "dev-api-key-change-me")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "dev-admin-password-change-me")

app = FastAPI(
    title="Human Answer API",
    version="1.0.0",
    description="Submit questions to a human operator and poll for the answer.",
)
security = HTTPBasic()


class QuestionCreate(BaseModel):
    question: str = Field(min_length=1, max_length=20_000)
    context: str | None = Field(default=None, max_length=50_000)
    client_reference: str | None = Field(default=None, max_length=200)


class QuestionCreated(BaseModel):
    id: str
    status: str
    created_at: str
    check_url: str


class QuestionResult(BaseModel):
    id: str
    status: str
    question: str
    context: str | None
    client_reference: str | None
    answer: str | None
    created_at: str
    answered_at: str | None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS questions (
                id TEXT PRIMARY KEY,
                question TEXT NOT NULL,
                context TEXT,
                client_reference TEXT,
                status TEXT NOT NULL CHECK(status IN ('pending', 'completed')),
                answer TEXT,
                created_at TEXT NOT NULL,
                answered_at TEXT
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_questions_status_created ON questions(status, created_at DESC)"
        )


init_db()


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    if x_api_key is None or not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def require_admin(
    credentials: Annotated[HTTPBasicCredentials, Depends(security)],
) -> str:
    good_user = secrets.compare_digest(credentials.username, ADMIN_USERNAME)
    good_password = secrets.compare_digest(credentials.password, ADMIN_PASSWORD)
    if not (good_user and good_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def row_to_result(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "status": row["status"],
        "question": row["question"],
        "context": row["context"],
        "client_reference": row["client_reference"],
        "answer": row["answer"],
        "created_at": row["created_at"],
        "answered_at": row["answered_at"],
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    "/v1/questions",
    response_model=QuestionCreated,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
def create_question(payload: QuestionCreate) -> dict[str, str]:
    question_id = f"q_{uuid.uuid4().hex}"
    created_at = utc_now()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO questions
                (id, question, context, client_reference, status, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (
                question_id,
                payload.question.strip(),
                payload.context.strip() if payload.context else None,
                payload.client_reference,
                created_at,
            ),
        )
    return {
        "id": question_id,
        "status": "pending",
        "created_at": created_at,
        "check_url": f"/v1/questions/{question_id}",
    }


@app.get(
    "/v1/questions/{question_id}",
    response_model=QuestionResult,
    dependencies=[Depends(require_api_key)],
)
def get_question(question_id: str) -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM questions WHERE id = ?", (question_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Question not found")
    return row_to_result(row)


def page_shell(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; max-width: 1100px; margin: 36px auto; padding: 0 18px; background: #f7f7f8; color: #1f2328; }}
h1 {{ margin-bottom: 8px; }}
.small {{ color: #666; font-size: 14px; }}
.card {{ background: white; border: 1px solid #ddd; border-radius: 12px; padding: 18px; margin: 16px 0; box-shadow: 0 1px 2px rgba(0,0,0,.04); }}
.pending {{ border-left: 5px solid #d29922; }}
.completed {{ border-left: 5px solid #1a7f37; }}
pre {{ white-space: pre-wrap; font: inherit; background: #f6f8fa; padding: 12px; border-radius: 8px; }}
textarea {{ width: 100%; min-height: 140px; box-sizing: border-box; padding: 10px; font: inherit; }}
button {{ margin-top: 10px; padding: 9px 14px; cursor: pointer; }}
code {{ background: #eee; padding: 2px 5px; border-radius: 4px; }}
</style>
</head>
<body>{body}</body>
</html>"""


@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(_: Annotated[str, Depends(require_admin)]) -> str:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM questions ORDER BY created_at DESC LIMIT 100"
        ).fetchall()

    pending = sum(1 for row in rows if row["status"] == "pending")
    cards: list[str] = []
    for row in rows:
        qid = html.escape(row["id"])
        question = html.escape(row["question"])
        context = html.escape(row["context"] or "")
        answer = html.escape(row["answer"] or "")
        client_reference = html.escape(row["client_reference"] or "")
        status_name = row["status"]
        context_html = f"<p><b>Context</b></p><pre>{context}</pre>" if context else ""
        ref_html = (
            f"<span>Client reference: <code>{client_reference}</code></span> · "
            if client_reference
            else ""
        )
        button_text = "Save answer" if status_name == "pending" else "Update answer"
        cards.append(
            f"""
            <section class="card {status_name}">
              <div class="small">{ref_html}<code>{qid}</code> · {html.escape(row['created_at'])} · <b>{status_name}</b></div>
              <h3>Question</h3>
              <pre>{question}</pre>
              {context_html}
              <form method="post" action="/admin/questions/{qid}/answer">
                <label><b>Your answer</b></label>
                <textarea name="answer" required>{answer}</textarea>
                <button type="submit">{button_text}</button>
              </form>
            </section>
            """
        )

    if not cards:
        cards.append('<section class="card"><p>No questions yet.</p></section>')

    body = f"""
      <h1>Human Answer Dashboard</h1>
      <p class="small">Pending: <b>{pending}</b> · Showing the newest {len(rows)} questions.</p>
      {''.join(cards)}
    """
    return page_shell("Human Answer Dashboard", body)


@app.post("/admin/questions/{question_id}/answer")
def admin_answer(
    question_id: str,
    answer: Annotated[str, Form(min_length=1)],
    _: Annotated[str, Depends(require_admin)],
) -> RedirectResponse:
    cleaned_answer = answer.strip()
    if not cleaned_answer:
        raise HTTPException(status_code=422, detail="Answer cannot be empty")

    with get_db() as conn:
        cursor = conn.execute(
            """
            UPDATE questions
            SET answer = ?, status = 'completed', answered_at = ?
            WHERE id = ?
            """,
            (cleaned_answer, utc_now(), question_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Question not found")

    return RedirectResponse(url="/admin", status_code=303)
