import sqlite3

import pytest

from enterprise_mcp_assistant.persistence.database import Database


def test_database_initialization(tmp_path) -> None:
    database = Database(tmp_path / "assistant.db")
    database.initialize()

    with database.connection() as connection:
        tables = connection.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type = 'table'
            """
        ).fetchall()

    table_names = {row["name"] for row in tables}

    assert "conversations" in table_names
    assert "messages" in table_names


def test_conversation_and_messages_persist(tmp_path) -> None:
    database_path = tmp_path / "assistant.db"

    database = Database(database_path)
    database.initialize()

    conversation_id = database.create_conversation("Sales Analysis")

    database.add_message(
        conversation_id,
        "user",
        "Analyze November sales.",
    )

    database.add_message(
        conversation_id,
        "assistant",
        "I'll analyze the available sales data.",
    )

    reopened_database = Database(database_path)
    conversation = reopened_database.get_conversation(conversation_id)

    assert conversation is not None
    assert conversation["title"] == "Sales Analysis"
    assert len(conversation["messages"]) == 2


def test_message_requires_existing_conversation(tmp_path) -> None:
    database = Database(tmp_path / "assistant.db")
    database.initialize()

    with pytest.raises(sqlite3.IntegrityError):
        database.add_message(
            "non-existent-conversation",
            "user",
            "This should fail.",
        )


def test_unknown_conversation_returns_none(tmp_path) -> None:
    database = Database(tmp_path / "assistant.db")
    database.initialize()

    assert database.get_conversation("unknown-id") is None


def test_list_conversations_includes_latest_message(tmp_path) -> None:
    database = Database(tmp_path / "assistant.db")
    database.initialize()

    first_id = database.create_conversation("First conversation")
    second_id = database.create_conversation("Second conversation")

    database.add_message(first_id, "user", "Question one")
    database.add_message(first_id, "assistant", "Answer one")
    database.add_message(second_id, "user", "Question two")

    conversations = database.list_conversations()
    by_id = {item["id"]: item for item in conversations}

    assert len(conversations) == 2
    assert by_id[first_id]["last_message"] == "Answer one"
    assert by_id[second_id]["last_message"] == "Question two"


def test_list_conversations_rejects_invalid_limit(tmp_path) -> None:
    database = Database(tmp_path / "assistant.db")
    database.initialize()

    with pytest.raises(ValueError, match="between 1 and 100"):
        database.list_conversations(101)
