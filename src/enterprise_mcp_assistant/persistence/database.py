import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

MessageRole = Literal["system", "user", "assistant", "tool"]


class Database:
    """SQLite persistence manager."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Open a connection with automatic commit and rollback."""
        self.path.parent.mkdir(parents=True, exist_ok=True)

        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")

        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create the application database schema."""
        with self.connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (
                        role IN ('system', 'user', 'assistant', 'tool')
                    ),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS
                    idx_messages_conversation
                ON messages(conversation_id);
                """
            )

    def list_conversations(self, limit: int = 50) -> list[dict[str, object]]:
        """List recent conversations with their latest message."""
        if not 1 <= limit <= 100:
            raise ValueError("Conversation limit must be between 1 and 100.")

        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    c.id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    (
                        SELECT content
                        FROM messages
                        WHERE conversation_id = c.id
                        ORDER BY rowid DESC
                        LIMIT 1
                    ) AS last_message
                FROM conversations AS c
                ORDER BY c.updated_at DESC, c.rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [dict(row) for row in rows]

    def create_conversation(
        self,
        title: str = "New conversation",
    ) -> str:
        """Create a conversation and return its ID."""
        conversation_id = str(uuid4())

        with self.connection() as connection:
            connection.execute(
                "INSERT INTO conversations (id, title) VALUES (?, ?)",
                (conversation_id, title),
            )

        return conversation_id

    def add_message(
        self,
        conversation_id: str,
        role: MessageRole,
        content: str,
    ) -> str:
        """Save a message to an existing conversation."""
        message_id = str(uuid4())

        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO messages (id, conversation_id, role, content)
                VALUES (?, ?, ?, ?)
                """,
                (message_id, conversation_id, role, content),
            )

            connection.execute(
                """
                UPDATE conversations
                SET updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (conversation_id,),
            )

        return message_id

    def get_conversation(self, conversation_id: str) -> dict[str, object] | None:
        """Retrieve a conversation and its messages."""
        with self.connection() as connection:
            conversation = connection.execute(
                "SELECT * FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()

            if conversation is None:
                return None

            messages = connection.execute(
                """
                SELECT * FROM messages
                WHERE conversation_id = ?
                ORDER BY rowid
                """,
                (conversation_id,),
            ).fetchall()

        return {
            **dict(conversation),
            "messages": [dict(message) for message in messages],
        }
