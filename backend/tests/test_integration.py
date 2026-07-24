# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""End-to-end integration tests for Project Aegis (Week 2).

These tests exercise the full HTTP pipeline against an isolated in-memory
SQLite database (see ``tests/conftest.py``). OpenA2A is forced into its mocked
path so no real CLI is required.

Coverage:
    1. Webhook receives ML-BOM → stores in DB + auto background scan.
    2. POST /api/scan/{mlbom_id} runs OpenA2A (mocked) → stores scan result.
    3. Policy evaluation returns the correct action (block/allow/default).
    4. Dashboard API returns the expected real-data structure.
    5. POST /api/audit/log stores audit events.
    6. Policy CRUD (create / read / update / delete / conflict).
    7. Migration modules are importable with a valid revision chain.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import pytest

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
VALID_MLBOM = {
    "cluster_name": "kind-aegis",
    "workload_name": "default/llama-server",
    "model_name": "vLLM",
    "framework": "vllm",
    "bom": {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "components": [
            {"type": "library", "name": "vllm", "version": "0.4.0"},
            {"type": "container", "name": "aegis/llama-server", "version": "0.1"},
        ],
    },
}


def _ingest(client, payload=None) -> dict:
    """POST a valid ML-BOM and return the created record."""
    resp = client.post("/webhook/mlbom", json=payload or VALID_MLBOM)
    assert resp.status_code == 200, resp.text
    return resp.json()


# --------------------------------------------------------------------------- #
# 1. Webhook end-to-end
# --------------------------------------------------------------------------- #
class TestWebhook:
    def test_valid_mlbom_is_stored(self, client):
        record = _ingest(client)
        assert record["id"] > 0
        assert record["workload_name"] == "default/llama-server"
        assert record["bom_json"]["bomFormat"] == "CycloneDX"

        # Visible via the list endpoint.
        resp = client.get("/api/mlbom")
        assert resp.status_code == 200
        assert any(m["id"] == record["id"] for m in resp.json())

    def test_automatic_background_scan_runs(self, client):
        """The webhook should trigger a background OpenA2A scan automatically."""
        record = _ingest(client)
        # Background tasks complete before TestClient returns, so the scan
        # should already be persisted.
        resp = client.get(f"/api/mlbom/{record['id']}/scans")
        assert resp.status_code == 200
        scans = resp.json()
        assert len(scans) == 1
        assert scans[0]["mocked"] is True
        assert scans[0]["governance_score"] == 85.0
        assert scans[0]["recommendations"] is not None

    def test_invalid_bom_format_returns_400(self, client):
        payload = {**VALID_MLBOM, "bom": {"bomFormat": "SPDX"}}
        resp = client.post("/webhook/mlbom", json=payload)
        assert resp.status_code == 400

    def test_non_dict_bom_returns_400(self, client):
        payload = {**VALID_MLBOM, "bom": "not-a-dict"}
        resp = client.post("/webhook/mlbom", json=payload)
        assert resp.status_code == 400

    def test_malformed_json_returns_400(self, client):
        resp = client.post(
            "/webhook/mlbom",
            data="{not valid json",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 400

    def test_missing_required_field_returns_400(self, client):
        resp = client.post("/webhook/mlbom", json={"cluster_name": "x"})
        assert resp.status_code == 400


# --------------------------------------------------------------------------- #
# 2. Scan trigger
# --------------------------------------------------------------------------- #
class TestScan:
    def test_manual_scan_stores_result(self, client):
        record = _ingest(client)
        # Drop the auto-created scan to test the manual endpoint in isolation.
        # (Just trigger another scan — it appends a second ScanResult.)
        resp = client.post(f"/api/scan/{record['id']}")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["mlbom_id"] == record["id"]
        assert data["scan_id"] > 0
        assert data["mocked"] is True
        assert data["governance_score"] == 85.0
        assert data["message"]  # install instructions present

    def test_scan_unknown_mlbom_returns_404(self, client):
        resp = client.post("/api/scan/99999")
        assert resp.status_code == 404


# --------------------------------------------------------------------------- #
# 3. Policy evaluation
# --------------------------------------------------------------------------- #
class TestPolicyEvaluation:
    def test_blocked_model_returns_block(self, client, seeded_policies):
        resp = client.get(
            "/api/policies/evaluate",
            params={"model_name": "vLLM", "action": "inference"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["action"] == "block"
        assert data["policy_name"] == "block-unauthorized-inference-servers"
        assert data["policy_id"] is not None
        assert data["model_name"] == "vLLM"

    def test_allowed_model_returns_allow(self, client, seeded_policies):
        resp = client.get("/api/policies/evaluate", params={"model_name": "llama3"})
        assert resp.status_code == 200
        assert resp.json()["action"] == "allow"

    def test_unknown_model_defaults_to_allow(self, client, seeded_policies):
        resp = client.get("/api/policies/evaluate", params={"model_name": "unknown-model"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["action"] == "allow"
        assert data["policy_id"] is None


# --------------------------------------------------------------------------- #
# 4. Dashboard
# --------------------------------------------------------------------------- #
class TestDashboard:
    def test_dashboard_returns_real_data(self, client, seeded_policies):
        _ingest(client)  # vLLM workload + auto background scan
        resp = client.get("/api/dashboard")
        assert resp.status_code == 200
        data = resp.json()
        # Expected keys from the Week 2 contract.
        for key in (
            "total_workloads",
            "governed_workloads",
            "compliance_score",
            "policy_violations",
            "recent_scans",
            "top_issues",
        ):
            assert key in data, f"missing dashboard key: {key}"
        assert data["total_workloads"] >= 1
        assert data["governed_workloads"] >= 1  # background scan ran
        assert isinstance(data["compliance_score"], int)
        assert isinstance(data["recent_scans"], list)
        assert data["recent_scans"]
        assert data["recent_scans"][0]["workload_name"] == "default/llama-server"

    def test_timeline_returns_one_point_per_day(self, client):
        resp = client.get("/api/dashboard/timeline", params={"days": 7})
        assert resp.status_code == 200
        data = resp.json()
        assert data["days"] == 7
        assert len(data["points"]) == 7
        assert "date" in data["points"][0]

    def test_workloads_lists_governance_status(self, client, seeded_policies):
        _ingest(client)
        resp = client.get("/api/dashboard/workloads")
        assert resp.status_code == 200
        body = resp.json()
        # Week 3 returns an envelope {workloads, total, limit, offset}.
        rows = body["workloads"]
        assert rows
        assert body["total"] >= 1
        row = rows[0]
        assert row["workload_name"] == "default/llama-server"
        assert row["governed"] is True
        assert row["policy_action"] == "block"  # vLLM is blocked by seed policy
        assert row["latest_score"] == 85.0
        assert row["status"] == "violation"  # block policy => violation


# --------------------------------------------------------------------------- #
# 5. Audit log
# --------------------------------------------------------------------------- #
class TestAuditLog:
    def test_post_and_list_audit_event(self, client, seeded_policies):
        # Resolve the block policy's id from the evaluate endpoint.
        ev = client.get("/api/policies/evaluate", params={"model_name": "vLLM"}).json()
        policy_id = ev["policy_id"]

        resp = client.post(
            "/api/audit/log",
            json={
                "policy_id": policy_id,
                "action": "block",
                "model_name": "vLLM",
                "action_type": "inference",
                "details": {"tool": "vllm-inference", "agent": "demo"},
            },
        )
        assert resp.status_code == 201, resp.text
        record = resp.json()
        assert record["id"] > 0
        assert record["action"] == "block"
        assert record["model_name"] == "vLLM"
        assert record["policy_id"] == policy_id
        assert record["details"]["tool"] == "vllm-inference"

        # Visible in the list.
        listing = client.get("/api/audit/log").json()
        assert any(a["id"] == record["id"] for a in listing)

    def test_post_with_unknown_mlbom_returns_400(self, client):
        resp = client.post(
            "/api/audit/log",
            json={"action": "allow", "mlbom_id": 99999, "model_name": "x"},
        )
        assert resp.status_code == 400


# --------------------------------------------------------------------------- #
# 6. Policy CRUD + conflict validation
# --------------------------------------------------------------------------- #
class TestPolicyCrud:
    def test_create_get_update_delete(self, client):
        # create
        resp = client.post(
            "/api/policies",
            json={
                "name": "mask-experimental",
                "description": "Mask experimental models.",
                "action": "mask",
                "model_names": ["experimental-1"],
                "is_active": True,
            },
        )
        assert resp.status_code == 201, resp.text
        policy = resp.json()
        pid = policy["id"]

        # get one
        assert client.get(f"/api/policies/{pid}").json()["name"] == "mask-experimental"

        # update
        upd = client.put(f"/api/policies/{pid}", json={"description": "updated desc"})
        assert upd.status_code == 200
        assert upd.json()["description"] == "updated desc"

        # delete
        assert client.delete(f"/api/policies/{pid}").status_code == 204
        assert client.get(f"/api/policies/{pid}").status_code == 404

    def test_duplicate_name_returns_409(self, client):
        client.post(
            "/api/policies",
            json={"name": "dup", "action": "allow", "model_names": ["a"]},
        )
        resp = client.post(
            "/api/policies",
            json={"name": "dup", "action": "allow", "model_names": ["b"]},
        )
        assert resp.status_code == 409

    def test_conflicting_active_policy_returns_409(self, client, seeded_policies):
        """A wildcard allow policy conflicts with the seeded block policy."""
        resp = client.post(
            "/api/policies",
            json={
                "name": "allow-everything",
                "action": "allow",
                "model_names": ["*"],
                "is_active": True,
            },
        )
        assert resp.status_code == 409

    def test_non_overlapping_policy_is_allowed(self, client, seeded_policies):
        """An allow policy for a brand-new model does not conflict."""
        resp = client.post(
            "/api/policies",
            json={
                "name": "allow-gpt4",
                "action": "allow",
                "model_names": ["gpt4"],
                "is_active": True,
            },
        )
        assert resp.status_code == 201


# --------------------------------------------------------------------------- #
# 7. Migration sanity (import + revision chain)
# --------------------------------------------------------------------------- #
class TestMigrations:
    def test_migrations_import_and_chain(self):
        versions_dir = Path(__file__).resolve().parent.parent / "migrations" / "versions"
        modules = []
        for f in sorted(versions_dir.glob("*.py")):
            if f.name.startswith("__"):
                continue
            mod = importlib.import_module(f"migrations.versions.{f.stem}")
            modules.append(mod)
        assert len(modules) >= 2  # 0001 + 0002

        # Build the revision chain and assert it is linear.
        by_rev = {m.revision: m for m in modules}
        heads = [m for m in modules if m.down_revision is None]
        assert len(heads) == 1, "expected exactly one base migration"
        chain = [heads[0]]
        while True:
            cur = chain[-1]
            nxt = [m for m in modules if m.down_revision == cur.revision]
            if not nxt:
                break
            assert len(nxt) == 1, f"branch detected at {cur.revision}"
            chain.append(nxt[0])
        assert {m.revision for m in chain} == set(by_rev.keys())

    @pytest.mark.skipif(
        not os.getenv("TEST_DATABASE_URL"),
        reason="TEST_DATABASE_URL (Postgres) not set — skipping live Postgres migration test",
    )
    def test_alembic_upgrade_and_downgrade_postgres(self):
        """Run a full alembic upgrade/downgrade against a real Postgres DB."""
        from alembic import command
        from alembic.config import Config

        cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", os.environ["TEST_DATABASE_URL"])
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")

    def test_alembic_upgrade_and_downgrade_sqlite(self, tmp_path, monkeypatch):
        """Run a full alembic upgrade/downgrade/upgrade on SQLite.

        This verifies every migration applies and reverses cleanly without a
        Postgres dependency. The migrations use a portable JSON type
        (JSONB on Postgres, JSON on SQLite) specifically so this passes.
        """
        from alembic import command
        from alembic.config import Config

        db_path = tmp_path / "aegis_mig_test.db"
        url = f"sqlite:///{db_path.as_posix()}"
        # env.py overrides the URL from DB_URL, so set it here.
        monkeypatch.setenv("DB_URL", url)

        cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")

        # Sanity: the upgraded SQLite DB should have all four tables.
        import sqlalchemy as sa

        engine = sa.create_engine(url)
        with engine.connect() as conn:
            names = set(
                conn.execute(sa.text("SELECT name FROM sqlite_master WHERE type='table'")).scalars()
            )
        engine.dispose()
        for expected in ("mlbom", "policy", "scan_result", "audit_log"):
            assert expected in names, f"table {expected} missing after upgrade"
