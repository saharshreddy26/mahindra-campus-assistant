
import hashlib
import re
import sqlite3
from datetime import datetime, date
from pathlib import Path

from processor import split_into_chunks


# Keep this path unchanged so the app uses its existing database.
DB_PATH = Path(__file__).parent / "campus_assistant.db"


def connect():
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db():
    """Create missing tables without deleting existing records."""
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
            FOREIGN KEY(document_id)
                REFERENCES documents(id) ON DELETE CASCADE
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

        if existing:
            return existing["id"]

        cur = con.execute("""
            INSERT INTO documents
            (
                title, source_type, category, branch, professor,
                announcement_date, event_date, deadline, url,
                content, content_hash, created_at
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

        chunks = split_into_chunks(cleaned)

        for chunk in chunks:
            con.execute(
                """
                INSERT INTO chunks (document_id, chunk_text)
                VALUES (?, ?)
                """,
                (doc_id, chunk)
            )

        return doc_id


def tokenize(text):
    return set(re.findall(r"[a-z0-9]{2,}", str(text).lower()))


# Words that usually do not identify the subject of a question.
STOPWORDS = {
    "what", "when", "where", "who", "which", "why", "how",
    "is", "are", "was", "were", "the", "a", "an", "and",
    "or", "for", "of", "to", "in", "on", "at", "by", "with",
    "my", "me", "i", "you", "your", "it", "this", "that",
    "tell", "show", "give", "find", "please", "can", "could",
    "would", "will", "do", "does", "did", "be", "about",
    "information", "details", "there", "any", "much"
}


# Related terms help retrieve announcements written in different ways.
SYNONYMS = {
    "due": {"deadline", "submission", "submit"},
    "deadline": {"due", "submission", "submit"},
    "submit": {"submission", "deadline", "due"},
    "submission": {"submit", "deadline", "due"},
    "last": {"final"},
    "final": {"last"},
    "event": {"activity", "programme", "program"},
    "activity": {"event", "programme", "program"},
    "programme": {"event", "activity"},
    "program": {"event", "activity"},
    "assignment": {"coursework"},
    "coursework": {"assignment"},
    "project": {"coursework"},
    "club": {"society"},
    "society": {"club"},
}


def prepare_query(query):
    """
    Remove common question words and prepare useful search terms.
    Keep the original subject words for accurate matching.
    """
    words = tokenize(query)
    useful_words = words - STOPWORDS

    # If a very short query contains only common words,
    # fall back to the original words.
    if not useful_words:
        useful_words = words

    expanded_words = set(useful_words)

    for word in useful_words:
        expanded_words.update(SYNONYMS.get(word, set()))

    return useful_words, expanded_words


def normalize_phrase(text):
    """Normalize text for phrase matching."""
    return " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))


def calculate_search_score(query, title, category, branch, chunk_text,
                           deadline, event_date):
    """
    Give more importance to title matches than ordinary content matches.
    Return zero when there is no useful match.
    """
    original_words, expanded_words = prepare_query(query)

    title_text = normalize_phrase(title)
    query_text = normalize_phrase(query)

    title_words = tokenize(title)
    category_words = tokenize(category)
    branch_words = tokenize(branch)
    content_words = tokenize(chunk_text)

    # Original query matches.
    title_matches = original_words & title_words
    content_matches = original_words & content_words
    category_matches = original_words & category_words
    branch_matches = original_words & branch_words

    # Related-word matches receive a smaller contribution.
    extra_words = expanded_words - original_words
    related_title_matches = extra_words & title_words
    related_content_matches = extra_words & content_words

    score = 0.0

    # Exact or partial phrase matches in the title are very useful.
    if query_text and query_text in title_text:
        score += 15

    # Title matches are more important than content matches.
    score += len(title_matches) * 5
    score += len(content_matches) * 2
    score += len(category_matches) * 1.5
    score += len(branch_matches) * 1

    # Synonyms help retrieval but do not outweigh exact matches.
    score += len(related_title_matches) * 1.5
    score += len(related_content_matches) * 0.75

    # Reward matching most of the meaningful original query.
    if original_words:
        coverage = len(original_words & (title_words | content_words |
                                         category_words | branch_words))
        score += 4 * (coverage / len(original_words))

    # A deadline-related question can benefit from records
    # that actually have a deadline stored.
    deadline_terms = {
        "due", "deadline", "submit", "submission",
        "last", "final", "date"
    }

    if original_words & deadline_terms and deadline:
        score += 1

    # Event-date questions can benefit from records with an event date.
    event_terms = {"event", "activity", "programme", "program"}

    if original_words & event_terms and event_date:
        score += 1

    return score


def search_chunks(query, limit=8):
    if not query or not query.strip():
        return []

    original_words, expanded_words = prepare_query(query)

    if not original_words:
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

    # Keep only the best matching chunk for each announcement.
    best_results = {}

    for row in rows:
        score = calculate_search_score(
            query=query,
            title=row["title"] or "",
            category=row["category"] or "",
            branch=row["branch"] or "",
            chunk_text=row["chunk_text"] or "",
            deadline=row["deadline"] or "",
            event_date=row["event_date"] or "",
        )

        if score <= 0:
            continue

        doc_id = row["id"]

        if (
            doc_id not in best_results
            or score > best_results[doc_id][0]
        ):
            best_results[doc_id] = (score, row)

    # Sort the announcements by relevance.
    scored = sorted(
        best_results.values(),
        key=lambda item: item[0],
        reverse=True
    )

    results = []

    for score, row in scored[:max(0, limit)]:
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

    return results


def list_items(category=None, upcoming_only=False, limit=100):
    with connect() as con:
        if category:
            rows = con.execute(
                """
                SELECT * FROM documents
                WHERE category=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (category, limit)
            ).fetchall()
        else:
            rows = con.execute(
                """
                SELECT * FROM documents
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
                id, title, source_type, category,
                professor, created_at
            FROM documents
            ORDER BY created_at DESC
        """).fetchall()

    return [dict(row) for row in rows]


def delete_document(doc_id):
    with connect() as con:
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
