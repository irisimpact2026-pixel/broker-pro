import pytest
from unittest.mock import patch, AsyncMock


@pytest.mark.asyncio
async def test_chat_message_requires_auth(client):
    resp = await client.post("/api/v1/chat/message", json={"message": "Bonjour"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_chat_intent_detection(client, client_token):
    """Vérifie que l'orchestrateur route vers le bon agent."""
    with patch("app.services.agent.call_llm", new=AsyncMock(return_value="Bonjour ! Je suis votre conseiller.")):
        resp = await client.post(
            "/api/v1/chat/message",
            json={"message": "Bonjour, j'ai besoin d'aide"},
            headers={"Authorization": f"Bearer {client_token}"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["agent"] == "agent_1"
    assert "conversation_id" in data
    assert "response" in data


@pytest.mark.asyncio
async def test_chat_routing_comparateur(client, client_token):
    with patch("app.services.agent.call_llm", new=AsyncMock(return_value="Voici le comparatif...")):
        resp = await client.post(
            "/api/v1/chat/message",
            json={"message": "Je voudrais comparer les offres d'assurance"},
            headers={"Authorization": f"Bearer {client_token}"},
        )
    assert resp.status_code == 200
    assert resp.json()["agent"] == "agent_2"


@pytest.mark.asyncio
async def test_chat_routing_sinistre(client, client_token):
    with patch("app.services.agent.call_llm", new=AsyncMock(return_value="Je suis désolé pour votre accident...")):
        resp = await client.post(
            "/api/v1/chat/message",
            json={"message": "J'ai eu un accident ce matin"},
            headers={"Authorization": f"Bearer {client_token}"},
        )
    assert resp.status_code == 200
    assert resp.json()["agent"] == "agent_6"


@pytest.mark.asyncio
async def test_chat_history(client, client_token):
    with patch("app.services.agent.call_llm", new=AsyncMock(return_value="Réponse test")):
        send_resp = await client.post(
            "/api/v1/chat/message",
            json={"message": "Test historique"},
            headers={"Authorization": f"Bearer {client_token}"},
        )
    conv_id = send_resp.json()["conversation_id"]

    hist_resp = await client.get(
        f"/api/v1/chat/history/{conv_id}",
        headers={"Authorization": f"Bearer {client_token}"},
    )
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()["messages"]) >= 2
