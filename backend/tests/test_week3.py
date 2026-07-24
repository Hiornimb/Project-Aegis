# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Week 3 integration tests: tamper-evident audit, WS policy sync, dashboard
enhancements, and the alerting system.

Runs against the same isolated in-memory SQLite DB as the Week 2 suite
(see ``conftest.py``). OpenA2A is mocked; alerting channels are not configured
so alert dispatch is exercised via the manager's "no channels" path plus a
monkeypatched sender.
"""

from __future__ import annotations

import importlib
import threading
from pathlib import Path

VALID_MLBOM = {
    "cluster_name": "kind-aegis",
    "workload_name": "default/llama-server",
    "model_name": "vLLM",
    "framework": "vllm",
    "bom": {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "components": [{"type": "library", "name": "vllm", "version": "0.4.0"}],
    },
}


def _ingest(client, payload=None) -> dict:
    resp = client.post("/webhook/mlbom", json=payload or VALID_MLBOM)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _post_audit(client, **overrides) -> dict:
    payload = {
        "action": "block",
        "model_name": "vLLM",
        "action_type": "inference",
        "agent_id": "agent-test-1",
        "tool_name": "vllm-inference",
        "input_summary": "prompt=hello",
        "decision_reason": "Matched policy 'block-unauthorized-inference-servers'.",
        "details": {"policy_name": "block-unauthorized-inference-servers"},
    }
    payload.update(overrides)
    resp = client.post("/api/audit/log", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


# --------------------------------------------------------------------------- #
# 1. Tamper-evident audit HMAC hash-chain
# --------------------------------------------------------------------------- #
class TestAuditChain:
    def test_post_stores_hmac_hash_and_previous_hash(self, client, seeded_policies):
        first = _post_audit(client)
        assert first["hmac_hash"]
        assert len(first["hmac_hash"]) == 64  # SHA-256 hex
        assert first["previous_hash"] == "0" * 64  # genesis

        second = _post_audit(client, action="allow", model_name="llama3")
        assert second["previous_hash"] == first["hmac_hash"]
        assert second["hmac_hash"] != first["hmac_hash"]

    def test_chain_verify_returns_valid(self, client, seeded_policies):
        _post_audit(client)
        _post_audit(client, action="allow", model_name="llama3")
        _post_audit(client, action="mask", model_name="Triton")

        resp = client.get("/api/audit/logs?chain_verify=true")
        assert resp.status_code == 200
        body = resp.json()
        assert body["chain"]["valid"] is True
        assert body["chain"]["total"] == 3
        assert body["chain"]["broken_at"] is None
        # Every row is annotated as valid.
        assert all(row["chain_valid"] is True for row in body["logs"])

    def test_tampering_breaks_the_chain(self, client, seeded_policies, session_factory):
        _post_audit(client)
        _post_audit(client, action="allow", model_name="llama3")

        # Tamper with the first row's decision_reason directly in the DB.
        db = session_factory()
        try:
            from src.models import AuditLog

            row = db.get(AuditLog, 1)
            assert row is not None
            row.decision_reason = "TAMPERED"
            db.commit()
        finally:
            db.close()

        resp = client.get("/api/audit/logs?chain_verify=true")
        body = resp.json()
        assert body["chain"]["valid"] is False
        assert body["chain"]["broken_at"] == 1

    def test_filter_violation_returns_only_block_mask(self, client, seeded_policies):
        _post_audit(client, action="block")  # violation
        _post_audit(client, action="allow", model_name="llama3")  # not a violation
        _post_audit(client, action="mask", model_name="Triton")  # violation

        resp = client.get("/api/audit/logs?filter=violation")
        assert resp.status_code == 200
        actions = [row["action"] for row in resp.json()["logs"]]
        assert set(actions) <= {"block", "mask"}
        assert "allow" not in actions

    def test_backward_compat_singular_log_endpoint(self, client, seeded_policies):
        _post_audit(client)
        resp = client.get("/api/audit/log")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
        assert resp.json()[0]["hmac_hash"]


# --------------------------------------------------------------------------- #
# 2. WebSocket policy sync
# --------------------------------------------------------------------------- #
class TestWebSocketPolicySync:
    def test_connect_receives_hello(self, client):
        with client.websocket_connect("/ws/policy-sync?agent_id=agent-1") as ws:
            msg = ws.receive_json()
        assert msg["type"] == "hello"
        assert msg["agent_id"] == "agent-1"

    def test_policy_create_broadcasts_to_agent(self, client, seeded_policies):
        """A connected agent receives a policy_update when a policy is created.

        The POST runs in a threadpool; broadcast_sync schedules the broadcast
        on the running loop. We run the POST from a separate thread so the WS
        can be read concurrently from the test thread.
        """
        received: list[dict] = []

        with client.websocket_connect("/ws/policy-sync?agent_id=agent-1") as ws:
            hello = ws.receive_json()
            assert hello["type"] == "hello"

            # Create a policy from another thread; this triggers the broadcast.
            def do_post():
                client.post(
                    "/api/policies",
                    json={
                        "name": "allow-gpt4-ws",
                        "action": "allow",
                        "model_names": ["gpt4"],
                        "is_active": True,
                    },
                )

            t = threading.Thread(target=do_post)
            t.start()
            # Read messages until we see the policy_update (skip heartbeats).
            for _ in range(5):
                try:
                    msg = ws.receive_json()
                except Exception:
                    break
                if msg.get("type") == "policy_update":
                    received.append(msg)
                    break
            t.join(timeout=5)

        assert received, "expected a policy_update message"
        assert received[0]["event"] == "create"
        assert received[0]["policy_id"] is not None

    def test_connection_count_reflected_in_readiness(self, client):
        # Initially no connections.
        assert client.get("/health/ready").json()["ws_connections"] == 0
        with client.websocket_connect("/ws/policy-sync?agent_id=a"):
            assert client.get("/health/ready").json()["ws_connections"] >= 1


# --------------------------------------------------------------------------- #
# 3. Enhanced dashboard APIs
# --------------------------------------------------------------------------- #
class TestDashboardWeek3:
    def test_summary_has_week3_fields(self, client, seeded_policies):
        _ingest(client)
        _post_audit(client)  # a violation
        data = client.get("/api/dashboard").json()
        for key in ("recent_violations", "score_trend", "top_issue_types"):
            assert key in data
        assert isinstance(data["recent_violations"], list)
        assert data["recent_violations"]
        assert data["recent_violations"][0]["action"] == "block"
        assert isinstance(data["score_trend"], list)
        assert len(data["score_trend"]) == 7  # 7-day trend

    def test_score_trend_endpoint(self, client, seeded_policies):
        _ingest(client)
        resp = client.get("/api/dashboard/score-trend?days=30")
        assert resp.status_code == 200
        body = resp.json()
        assert body["days"] == 30
        assert len(body["points"]) == 30

    def test_workloads_filter_and_pagination(self, client, seeded_policies):
        # Two workloads: vLLM (block => violation) + llama3 (allow => governed).
        _ingest(client)
        _ingest(
            client,
            {
                **VALID_MLBOM,
                "workload_name": "default/llama3",
                "model_name": "llama3",
            },
        )

        all_resp = client.get("/api/dashboard/workloads?status=all")
        assert all_resp.status_code == 200
        all_body = all_resp.json()
        assert all_body["total"] >= 2
        assert all_body["limit"] == 100
        assert all_body["offset"] == 0

        viol = client.get("/api/dashboard/workloads?status=violation").json()
        assert all(w["status"] == "violation" for w in viol["workloads"])
        assert any(w["workload_name"] == "default/llama-server" for w in viol["workloads"])

        gov = client.get("/api/dashboard/workloads?status=governed").json()
        assert all(w["status"] == "governed" for w in gov["workloads"])

        # Pagination.
        page = client.get("/api/dashboard/workloads?status=all&limit=1&offset=0").json()
        assert len(page["workloads"]) == 1
        assert page["total"] >= 2


# --------------------------------------------------------------------------- #
# 4. Alerting system
# --------------------------------------------------------------------------- #
class TestAlerting:
    def test_policy_violation_alert_dispatches(self, client, seeded_policies, monkeypatch):
        """POSTing a block audit event triggers alert_policy_violation (via a
        background task). We capture the dispatch with a monkeypatched sender."""
        from src.alerting import alert_manager

        calls: list[dict] = []
        monkeypatch.setattr(
            alert_manager,
            "dispatch_alert",
            lambda event_type, **kw: calls.append({"event_type": event_type, **kw}) or True,
        )

        _post_audit(client, action="block")
        # The background task runs after the response in TestClient.
        assert any(c["event_type"] == "policy_violation" for c in calls)

    def test_shadow_ai_alert_triggers_on_no_policy_match(self, client, monkeypatch):
        """A webhook for a model with no governing policy fires a shadow-AI alert."""
        from src.alerting import alert_manager

        calls: list[dict] = []
        monkeypatch.setattr(
            alert_manager,
            "dispatch_alert",
            lambda event_type, **kw: calls.append({"event_type": event_type, **kw}) or True,
        )

        # No seeded policies => no policy matches "rogue-model".
        _ingest(client, {**VALID_MLBOM, "model_name": "rogue-model"})
        assert any(c["event_type"] == "shadow_ai" for c in calls)

    def test_low_score_alert_triggers(self, client, seeded_policies, monkeypatch):
        """A scan scoring below the threshold fires a low-score alert.

        We force the mocked scan to return a low score.
        """
        from src.alerting import alert_manager
        from src.orchestrator import opena2a_scanner

        monkeypatch.setattr(
            opena2a_scanner,
            "_mock_review",
            lambda mlbom: opena2a_scanner.ParsedReview(
                governance_score=20.0,
                issues=[{"severity": "critical", "code": "low.score", "message": "low"}],
                recommendations=[],
            ),
        )
        # Real opena2a is unavailable in tests, so _mock_review is used; ensure
        # the mocked score path counts as "not mocked" for the alert by setting
        # the scanner's mocked flag handling: scan_mlbom sets mocked=True when
        # _opena2a_available() is False. The alert only fires for not-mocked
        # scans, so temporarily make the CLI "available" and patch _run to use
        # our low score.
        monkeypatch.setattr(opena2a_scanner, "_opena2a_available", lambda: True)
        monkeypatch.setattr(
            opena2a_scanner,
            "_run_opena2a_review",
            lambda bom_path: opena2a_scanner.ParsedReview(
                governance_score=20.0,
                issues=[{"severity": "critical", "code": "low.score", "message": "low"}],
                recommendations=[],
            ),
        )

        calls: list[dict] = []
        monkeypatch.setattr(
            alert_manager,
            "dispatch_alert",
            lambda event_type, **kw: calls.append({"event_type": event_type, **kw}) or True,
        )

        _ingest(client)
        assert any(c["event_type"] == "low_score" for c in calls)

    def test_alert_no_channels_is_safe(self, monkeypatch):
        """With no channels configured, dispatch_alert logs and returns False
        without raising."""
        from src.alerting import alert_manager

        # Ensure no alert channels are configured (Settings reads env at access
        # time, so deleting the env vars disables every channel deterministically).
        for var in (
            "SLACK_WEBHOOK_URL",
            "EMAIL_SMTP_HOST",
            "EMAIL_ALERT_TO",
            "EMAIL_SMTP_FROM",
        ):
            monkeypatch.delenv(var, raising=False)

        ok = alert_manager.dispatch_alert("policy_violation", message="test")
        assert ok is False


# --------------------------------------------------------------------------- #
# 5. Migration chain (0001 -> 0002 -> 0003) on SQLite
# --------------------------------------------------------------------------- #
class TestMigrationsWeek3:
    def test_migrations_import_and_chain(self):
        versions_dir = Path(__file__).resolve().parent.parent / "migrations" / "versions"
        modules = []
        for f in sorted(versions_dir.glob("*.py")):
            if f.name.startswith("__"):
                continue
            mod = importlib.import_module(f"migrations.versions.{f.stem}")
            modules.append(mod)
        assert len(modules) >= 3  # 0001 + 0002 + 0003

        heads = [m for m in modules if m.down_revision is None]
        assert len(heads) == 1
        chain = [heads[0]]
        while True:
            cur = chain[-1]
            nxt = [m for m in modules if m.down_revision == cur.revision]
            if not nxt:
                break
            assert len(nxt) == 1
            chain.append(nxt[0])
        assert {m.revision for m in chain} == {m.revision for m in modules}
        # The chain includes every migration; the head advances each week.
        assert len(chain) >= 3  # 0001 + 0002 + 0003 (+ later weeks)

    def test_alembic_upgrade_includes_audit_hmac_columns(self, tmp_path, monkeypatch):
        import sqlalchemy as sa
        from alembic import command
        from alembic.config import Config

        db_path = tmp_path / "aegis_mig_w3.db"
        url = f"sqlite:///{db_path.as_posix()}"
        monkeypatch.setenv("DB_URL", url)

        cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
        command.upgrade(cfg, "head")

        engine = sa.create_engine(url)
        with engine.connect() as conn:
            cols = set(conn.execute(sa.text("PRAGMA table_info(audit_log)")).fetchall())
        engine.dispose()
        col_names = {row[1] for row in cols}
        for expected in (
            "agent_id",
            "tool_name",
            "input_summary",
            "decision_reason",
            "hmac_hash",
            "previous_hash",
        ):
            assert expected in col_names, f"column {expected} missing after upgrade"
