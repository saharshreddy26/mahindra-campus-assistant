
import hashlib
import re
import sqlite3
from datetime import datetime, date
from pathlib import Path

from processor import split_into_chunks

# Keep this path unchanged so the app continues using its existing database file.
DB_PATH = Path(__file__).parent / "campus_assistant.db"


def connect():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db():
    """Create missing tables without deleting or replacing existing records."""
    with connect() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            source_type TEXT NOT NULL,
            category TEXT NOT NULL,
            branch TEXT DEFAULT '',
            professor TEXT DEFAULT '',
            announcement_date TEXT DEFAULT '',
            event_date TEXT DEFAULT '',
            deadline TEXT DEFAULT '',
            url TEXT DEFAULT '',
            content TEXT NOT NULL,
            content_hash TEXT UNIQUE,
            created_at TEXT NOT NULL
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            chunk_text TEXT NOT NULL,
            FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
        )
        """)


def normalize_for_hash(text):
    return re.sub(r"\s+", " ", text.lower()).strip()


def add_document(
    title,
    source_type,
    category,
    branch,
    professor,
    announcement_date,
    event_date,
    deadline,
    text,
    url=""
):
    cleaned = text.strip()

    if not cleaned:
        raise ValueError("Cannot save an announcement with empty content.")

    content_hash = hashlib.sha256(
        normalize_for_hash(cleaned).encode("utf-8")
    ).hexdigest()

    now = datetime.now().isoformat(timespec="seconds")

    with connect() as con:
        existing = con.execute(
            "SELECT id FROM documents WHERE content_hash=?",
            (content_hash,)
        ).fetchone()

        # Prevent duplicate announcements from being stored.
        if existing:
            return existing["id"]

        cur = con.execute("""
            INSERT INTO documents
            (
                title,
                source_type,
                category,
                branch,
                professor,
                announcement_date,
                event_date,
                deadline,
                url,
                content,
                content_hash,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            title,
            source_type,
            category,
            branch,
            professor,
            announcement_date,
            event_date,
            deadline,
            url,
            cleaned,
            content_hash,
            now,
        ))

        doc_id = cur.lastrowid

        # Split the announcement into smaller searchable sections.
        chunks = split_into_chunks(cleaned)

        for chunk in chunks:
            con.execute(
                "INSERT INTO chunks (document_id, chunk_text) VALUES (?, ?)",
                (doc_id, chunk)
            )

        return doc_id


def tokenize(text):
    return set(re.findall(r"[a-z0-9]{2,}", text.lower()))


def search_chunks(query, limit=8):
    qwords = tokenize(query)

    if not qwords:
        return []

    with connect() as con:
        rows = con.execute("""
            SELECT
                c.chunk_text,
                d.id,
                d.title,
                d.source_type,
                d.category,
                d.branch,
                d.professor,
                d.announcement_date,
                d.event_date,
                d.deadline,
                d.url
            FROM chunks c
            JOIN documents d ON c.document_id = d.id
        """).fetchall()

    scored = []

    for row in rows:
        words = tokenize(
            row["chunk_text"]
            + " "
            + row["title"]
            + " "
            + row["category"]
            + " "
            + (row["branch"] or "")
        )

        overlap = len(qwords & words)

        if overlap:
            score = overlap / max(1, len(qwords))
            scored.append((score, row))

    scored.sort(key=lambda item: item[0], reverse=True)

    results = []
    seen = set()

    for score, row in scored:
        if row["id"] in seen:
            continue

        seen.add(row["id"])

        results.append({
            "title": row["title"],
            "source_type": row["source_type"],
            "category": row["category"],
            "branch": row["branch"],
            "professor": row["professor"],
            "announcement_date": row["announcement_date"],
            "event_date": row["event_date"],
            "deadline": row["deadline"],
            "url": row["url"],
            "excerpt": row["chunk_text"][:1200],
        })

        if len(results) >= limit:
            break

    return results


def list_items(category=None, upcoming_only=False, limit=100):
    with connect() as con:
        if category:
            rows = con.execute(
                """
                SELECT *
                FROM documents
                WHERE category=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (category, limit)
            ).fetchall()
        else:
            rows = con.execute(
                """
                SELECT *
                FROM documents
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,)
            ).fetchall()

    items = []
    today = date.today().isoformat()

    for row in rows:
        item = dict(row)

        content = item["content"] or ""

        item["summary"] = (
            content[:350] + "..."
            if len(content) > 350
            else content
        )

        item["source_title"] = item["title"]

        items.append(item)

    if upcoming_only:
        items = [
            item for item in items
            if (
                item["deadline"]
                and item["deadline"] >= today
            )
            or (
                item["event_date"]
                and item["event_date"] >= today
            )
        ]

        items.sort(
            key=lambda item: item["deadline"] or item["event_date"]
        )

        items = items[:limit]

    return items


def list_documents():
    with connect() as con:
        rows = con.execute("""
            SELECT
                id,
                title,
                source_type,
                category,
                professor,
                created_at
            FROM documents
            ORDER BY created_at DESC
        """).fetchall()

    return [dict(row) for row in rows]


def delete_document(doc_id):
    with connect() as con:
        # Foreign-key cascade also removes associated chunks.
        con.execute(
            "DELETE FROM documents WHERE id=?",
            (doc_id,)
        )


def get_stats():
    with connect() as con:
        docs = con.execute(
            "SELECT COUNT(*) FROM documents"
        ).fetchone()[0]

        chunks = con.execute(
            "SELECT COUNT(*) FROM chunks"
        ).fetchone()[0]

    return {
        "documents": docs,
        "chunks": chunks
    }
