"""SQLite + numpy vector store. No external database process required."""
import json
import sqlite3
from dataclasses import dataclass
from typing import Iterable

import numpy as np

from . import config, llm

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    path TEXT NOT NULL,
    kind TEXT NOT NULL,
    meta TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL,
    text TEXT NOT NULL,
    embedding BLOB
);
CREATE INDEX IF NOT EXISTS chunks_document_id ON chunks(document_id);
"""


@dataclass
class Hit:
    document_id: int
    document_name: str
    ordinal: int
    text: str
    score: float


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def chunk_text(text: str, size: int | None = None, overlap: int | None = None) -> list[str]:
    size = size or config.CHUNK_CHARS
    overlap = overlap or config.CHUNK_OVERLAP
    clean = text.strip()
    if not clean:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(start + size, len(clean))
        chunks.append(clean[start:end])
        if end == len(clean):
            break
        start = end - overlap
    return chunks


async def add_document(name: str, path: str, kind: str, text: str, meta: dict | None = None) -> dict:
    chunks = chunk_text(text)
    embeddings = await llm.embed(chunks) if chunks else []
    conn = connect()
    with conn:
        cur = conn.execute(
            "INSERT INTO documents (name, path, kind, meta) VALUES (?, ?, ?, ?)",
            (name, path, kind, json.dumps(meta or {}, ensure_ascii=False)),
        )
        doc_id = int(cur.lastrowid)
        conn.executemany(
            "INSERT INTO chunks (document_id, ordinal, text, embedding) VALUES (?, ?, ?, ?)",
            [
                (doc_id, i, chunk, np.asarray(vec, dtype=np.float32).tobytes())
                for i, (chunk, vec) in enumerate(zip(chunks, embeddings))
            ],
        )
    conn.close()
    return {"id": doc_id, "name": name, "kind": kind, "chunks": len(chunks)}


def list_documents() -> list[dict]:
    conn = connect()
    rows = conn.execute(
        "SELECT d.id, d.name, d.kind, d.path, d.created_at, COUNT(c.id) AS chunks "
        "FROM documents d LEFT JOIN chunks c ON c.document_id = d.id "
        "GROUP BY d.id ORDER BY d.id DESC"
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def delete_document(doc_id: int) -> bool:
    conn = connect()
    with conn:
        cur = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    conn.close()
    return cur.rowcount > 0


def _load_matrix(rows: Iterable[sqlite3.Row]) -> tuple[np.ndarray, list[sqlite3.Row]]:
    kept: list[sqlite3.Row] = []
    vectors: list[np.ndarray] = []
    for row in rows:
        if row["embedding"] is None:
            continue
        kept.append(row)
        vectors.append(np.frombuffer(row["embedding"], dtype=np.float32))
    if not kept:
        return np.zeros((0, 0), dtype=np.float32), []
    return np.vstack(vectors), kept


async def search(query: str, top_k: int = 5, document_ids: list[int] | None = None) -> list[Hit]:
    conn = connect()
    sql = (
        "SELECT c.document_id, c.ordinal, c.text, c.embedding, d.name AS document_name "
        "FROM chunks c JOIN documents d ON d.id = c.document_id"
    )
    params: list[object] = []
    if document_ids:
        placeholders = ",".join("?" for _ in document_ids)
        sql += f" WHERE c.document_id IN ({placeholders})"
        params.extend(document_ids)
    rows = conn.execute(sql, params).fetchall()
    conn.close()

    matrix, kept = _load_matrix(rows)
    if not kept:
        return []

    query_vec = np.asarray((await llm.embed([query]))[0], dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1) * np.linalg.norm(query_vec)
    norms[norms == 0] = 1e-9
    scores = matrix @ query_vec / norms
    order = np.argsort(-scores)[:top_k]
    return [
        Hit(
            document_id=kept[i]["document_id"],
            document_name=kept[i]["document_name"],
            ordinal=kept[i]["ordinal"],
            text=kept[i]["text"],
            score=float(scores[i]),
        )
        for i in order
    ]
