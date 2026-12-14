from fastapi.testclient import TestClient

from enterprise_mcp_assistant.main import create_app
from enterprise_mcp_assistant.persistence.database import Database


def test_health_check_returns_healthy_status(tmp_path) -> None:
    database = Database(tmp_path / "assistant.db")
    app = create_app(database=database, connect_integrations=False)

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}
    assert database.path.exists()


def test_conversation_api_lists_saved_conversations(tmp_path) -> None:
    database = Database(tmp_path / "assistant.db")
    app = create_app(database=database, connect_integrations=False)

    with TestClient(app) as client:
        initial = client.get("/api/conversations")
        assert initial.status_code == 200
        assert initial.json() == []

        created = client.post("/api/conversations")
        assert created.status_code == 200

        conversation_id = created.json()["conversation_id"]
        database.add_message(conversation_id, "user", "Test question")

        response = client.get("/api/conversations")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == conversation_id
    assert response.json()[0]["last_message"] == "Test question"
