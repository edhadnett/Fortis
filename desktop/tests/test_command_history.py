"""Slash commands have to survive a redraw.

They were answered straight into the browser and never stored, so switching
engagement wiped the command, the reply and any report download link with it.
A report that had really been written looked like nothing had happened.
"""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from server.app import app as server_app

    with TestClient(server_app) as c:
        yield c
        # These tests set an active engagement. Leaving it set would leak into
        # tests that expect none, so clear it on the way out.
        c.delete("/engagements/active/local")


def _engagement(client, name="Command History"):
    e = client.post(
        "/engagements", json={"client_name": name, "engagement_name": "Slash"}
    ).json()
    client.post("/engagements/active", json={"user_id": "local", "engagement_id": e["id"]})
    return e


def _history(client, eid):
    return client.get(f"/chat/history/{eid}").json().get("turns", [])


def test_a_slash_command_and_its_reply_are_stored(client):
    e = _engagement(client)
    before = len(_history(client, e["id"]))

    r = client.post("/api/command", json={"text": "/whoami"})
    assert r.status_code == 200, r.text

    turns = _history(client, e["id"])
    assert len(turns) == before + 2
    assert turns[-2]["role"] == "user"
    assert turns[-2]["content"] == "/whoami"
    assert turns[-1]["role"] == "assistant"
    assert turns[-1]["content"] == r.json()["text"]


def test_an_unknown_command_is_not_stored(client):
    e = _engagement(client, "Unknown Command")
    before = len(_history(client, e["id"]))

    r = client.post("/api/command", json={"text": "/not-a-command"})
    assert r.status_code == 400

    assert len(_history(client, e["id"])) == before


def test_storing_never_breaks_the_reply(client, monkeypatch):
    _engagement(client, "Broken Store")

    def boom(*a, **k):
        raise RuntimeError("disk is on fire")

    monkeypatch.setattr("server.app.store.append_chat_message", boom)

    r = client.post("/api/command", json={"text": "/whoami"})
    assert r.status_code == 200
    assert r.json()["text"]
