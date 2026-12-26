from __future__ import annotations


def test_api_flow_needs_scope_then_exports(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["llm_mode"] == "mock"

        case = client.post(
            "/api/cases",
            json={"category": "investment fraud", "subject_profile": "Synthetic suspect."},
        ).json()
        assert case["reference"].startswith("TN-CYB-")

        account = client.post(
            f"/api/cases/{case['id']}/accounts",
            json={"platform": "telegram", "handle": "@demo_api", "outbound_allowed": True, "connector_status": "connected"},
        ).json()
        conversation = client.post(
            f"/api/cases/{case['id']}/conversations",
            json={"account_id": account["id"]},
        ).json()

        blocked = client.post(
            f"/api/conversations/{conversation['id']}/inbound",
            json={"text": "Pay to demo.trap1@okaxis now."},
        )
        assert blocked.status_code == 409

        scope = client.put(
            f"/api/cases/{case['id']}/scope",
            json={"objective": "Find the payment handle.", "approved": True, "approved_by": "Inspector"},
        ).json()
        assert scope["approved"] is True

        turn = client.post(
            f"/api/conversations/{conversation['id']}/inbound",
            json={"text": "Pay to demo.trap1@okaxis now."},
        )
        assert turn.status_code == 200
        body = turn.json()
        assert body["reply"]
        assert body["send_after_seconds"] > 0
        assert any(item["kind"] == "upi" for item in body["indicators"])

        graph = client.get(f"/api/cases/{case['id']}/graph").json()
        assert graph["requires_human_review"] is True
        assert graph["nodes"]

        export = client.post(f"/api/cases/{case['id']}/exports?fmt=csv")
        assert export.status_code == 201
        export_id = export.json()["id"]
        assert client.get(f"/api/exports/{export_id}/verify").json()["ok"] is True

        assert client.post(f"/api/conversations/{conversation['id']}/pause").json()["status"] == "paused"
        assert client.post(f"/api/conversations/{conversation['id']}/takeover").json()["status"] == "taken_over"
        assert client.post(f"/api/conversations/{conversation['id']}/stop").json()["status"] == "stopped"


def test_seed_endpoint_builds_synthetic_case(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as client:
        seeded = client.post("/api/admin/seed").json()
        assert seeded["seeded"] is True
        assert seeded["accounts"] == 3

        graph = client.get(f"/api/cases/{seeded['case_id']}/graph").json()
        exact = [edge for edge in graph["edges"] if edge["type"] == "exact_identifier"]
        assert exact
        assert all(edge["identity_claimed"] is False for edge in graph["edges"])
