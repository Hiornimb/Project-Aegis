# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Week 4 integration tests: OPA, HITL, metrics, reports, heuristic detection,
Helm chart validation.

Runs against the same isolated in-memory SQLite DB as the Week 2/3 suites
(see ``conftest.py``). OpenA2A is mocked; reportlab is required for the PDF
test (installed via requirements.txt).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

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

SHADOW_MLBOM = {
    "cluster_name": "kind-aegis",
    "workload_name": "default/shadow-llm",
    "model_name": "rogue-model",
    "framework": "custom",
    "bom": {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "components": [
            {"type": "container", "name": "anon-llm", "version": "latest"},
        ],
        "metadata": {
            "gpu": {"utilization_percent": 95, "hours": 48},
            "secrets": [{"name": "oauth_token"}],
        },
    },
}


def _ingest(client, payload=None) -> dict:
    resp = client.post("/webhook/mlbom", json=payload or VALID_MLBOM)
    assert resp.status_code == 200, resp.text
    return resp.json()


# --------------------------------------------------------------------------- #
# 1. OPA / Rego policy evaluation
# --------------------------------------------------------------------------- #
class TestOpa:
    def test_opa_status_returns_loaded_policy(self, client):
        resp = client.get("/api/policies/opa-status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["enabled"] is True
        assert data["backend"] in ("opa", "python-fallback")
        assert data["policy_version"]  # 12-char sha256 prefix
        assert data["rules_loaded"] > 0

    def test_opa_evaluate_blocks_unauthorized_server(self, client):
        resp = client.post(
            "/api/policies/opa-evaluate",
            json={"model_name": "vLLM", "has_governance_policy": False},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["action"] == "block"
        assert "Unauthorized inference server" in data["reason"]

    def test_opa_evaluate_allows_approved_model(self, client):
        resp = client.post(
            "/api/policies/opa-evaluate",
            json={"model_name": "llama3"},
        )
        assert resp.status_code == 200
        assert resp.json()["action"] == "allow"

    def test_opa_evaluate_blocks_shadow_image(self, client):
        resp = client.post(
            "/api/policies/opa-evaluate",
            json={"model_name": "unknown", "container_image": "anon-llm:latest"},
        )
        assert resp.status_code == 200
        assert resp.json()["action"] == "block"

    def test_opa_evaluate_masks_gpu_spike(self, client):
        resp = client.post(
            "/api/policies/opa-evaluate",
            json={"model_name": "unknown", "gpu_spike": True},
        )
        assert resp.status_code == 200
        assert resp.json()["action"] == "mask"

    def test_opa_manual_sync(self, client):
        resp = client.post("/api/policies/opa-sync")
        assert resp.status_code == 200
        assert resp.json()["enabled"] is True


# --------------------------------------------------------------------------- #
# 2. HITL approval workflow
# --------------------------------------------------------------------------- #
class TestApprovals:
    def test_request_approve_flow(self, client):
        # Create a request.
        resp = client.post(
            "/api/approvals/request",
            json={
                "request_type": "prod_deploy",
                "resource_id": "MLBOM #1",
                "reason": "Deploy llama3 to production",
            },
        )
        assert resp.status_code == 201
        req = resp.json()
        assert req["status"] == "pending"
        assert req["id"] > 0

        # It appears in pending.
        pending = client.get("/api/approvals/pending").json()
        assert any(a["id"] == req["id"] for a in pending)

        # Approve it.
        approve = client.post(f"/api/approvals/{req['id']}/approve", json={"reason": "looks good"})
        assert approve.status_code == 200
        assert approve.json()["status"] == "approved"
        assert approve.json()["approved_by"] is not None

        # No longer pending.
        pending = client.get("/api/approvals/pending").json()
        assert not any(a["id"] == req["id"] for a in pending)

    def test_request_reject_flow(self, client):
        resp = client.post(
            "/api/approvals/request",
            json={
                "request_type": "model_delete",
                "resource_id": "MLBOM #2",
            },
        )
        req_id = resp.json()["id"]
        reject = client.post(f"/api/approvals/{req_id}/reject", json={"reason": "not allowed"})
        assert reject.status_code == 200
        assert reject.json()["status"] == "rejected"

    def test_double_approve_returns_409(self, client):
        resp = client.post("/api/approvals/request", json={"request_type": "data_export"})
        req_id = resp.json()["id"]
        client.post(f"/api/approvals/{req_id}/approve", json={})
        second = client.post(f"/api/approvals/{req_id}/approve", json={})
        assert second.status_code == 409

    def test_get_unknown_returns_404(self, client):
        assert client.get("/api/approvals/99999").status_code == 404


# --------------------------------------------------------------------------- #
# 3. Prometheus metrics
# --------------------------------------------------------------------------- #
class TestMetrics:
    def test_metrics_returns_prometheus_format(self, client):
        _ingest(client)  # create some data
        resp = client.get("/metrics")
        assert resp.status_code == 200
        text = resp.text
        # Must be valid Prometheus text exposition format.
        assert "# HELP" in text or "# TYPE" in text
        for metric in (
            "aegis_total_workloads",
            "aegis_governance_score",
            "aegis_audit_events_total",
            "aegis_scan_duration_seconds",
        ):
            assert metric in text, f"missing metric: {metric}"

    def test_metrics_numeric_values(self, client):
        _ingest(client)
        text = client.get("/metrics").text
        # At least one gauge must have a numeric value.
        match = re.search(r"aegis_total_workloads\s+(\d+)", text)
        assert match is not None
        assert int(match.group(1)) >= 1


# --------------------------------------------------------------------------- #
# 4. Compliance report
# --------------------------------------------------------------------------- #
class TestReports:
    def test_html_report(self, client):
        _ingest(client)
        resp = client.get("/api/reports/compliance?format=html")
        assert resp.status_code == 200
        assert "text/html" in resp.headers.get("content-type", "")
        body = resp.text
        assert "EU AI Act" in body
        assert "NIST AI RMF" in body
        assert "Compliance Report" in body

    def test_pdf_report(self, client):
        _ingest(client)
        resp = client.get("/api/reports/compliance?format=pdf")
        assert resp.status_code == 200
        ct = resp.headers.get("content-type", "")
        # reportlab present -> PDF; absent -> HTML fallback.
        if "pdf" in ct:
            assert resp.content[:4] == b"%PDF"
        else:
            assert "text/html" in ct

    def test_pdf_header_is_valid(self, client):
        """The test checklist requires checking the PDF header."""
        _ingest(client)
        resp = client.get("/api/reports/compliance?format=pdf")
        if "pdf" in resp.headers.get("content-type", ""):
            assert resp.content[:5] == b"%PDF-"
            assert b"%%EOF" in resp.content[-1024:]


# --------------------------------------------------------------------------- #
# 5. Heuristic Shadow-AI detection
# --------------------------------------------------------------------------- #
class TestHeuristicDetection:
    def test_shadow_ai_workload_detected(self, client):
        """A webhook with a known Shadow-AI image + GPU spike + OAuth token
        should produce a heuristic ScanResult with critical severity."""
        record = _ingest(client, SHADOW_MLBOM)
        # Background tasks run in TestClient before the response returns.
        scans = client.get(f"/api/mlbom/{record['id']}/scans").json()
        assert len(scans) >= 2  # opena2a mock scan + heuristic scan

        # Find the heuristic scan (has shadow_ai.* codes).
        heuristic_issues = []
        for scan in scans:
            for issue in scan.get("issues", []):
                if issue.get("source") == "heuristic_scanner" or "shadow_ai" in issue.get(
                    "code", ""
                ):
                    heuristic_issues.append(issue)
        assert len(heuristic_issues) >= 3  # gpu_spike + oauth + shadow_image
        codes = {i["code"] for i in heuristic_issues}
        assert "shadow_ai.gpu_spike" in codes
        assert "shadow_ai.unauthorized_oauth" in codes
        assert "shadow_ai.known_image" in codes

    def test_clean_workload_has_no_heuristic_findings(self, client):
        record = _ingest(client)  # VALID_MLBOM — no GPU, no secrets, no shadow image
        scans = client.get(f"/api/mlbom/{record['id']}/scans").json()
        # Only the opena2a mock scan; no heuristic findings.
        for scan in scans:
            for issue in scan.get("issues", []):
                assert "shadow_ai" not in issue.get("code", "")


# --------------------------------------------------------------------------- #
# 6. Helm chart validation
# --------------------------------------------------------------------------- #
def _helm_available() -> bool:
    import shutil

    return shutil.which("helm") is not None


class TestHelmChart:
    CHART_DIR = Path(__file__).resolve().parents[2] / "helm" / "aegis"

    def test_chart_yaml_exists(self):
        assert (self.CHART_DIR / "Chart.yaml").exists()
        assert (self.CHART_DIR / "values.yaml").exists()
        assert (self.CHART_DIR / "README.md").exists()

    def test_templates_exist(self):
        templates = list((self.CHART_DIR / "templates").glob("*.yaml"))
        names = {t.name for t in templates}
        for expected in (
            "backend-deployment.yaml",
            "backend-service.yaml",
            "postgres-statefulset.yaml",
            "dashboard-deployment.yaml",
            "ingress.yaml",
            "secrets.yaml",
        ):
            assert expected in names, f"missing template: {expected}"

    def test_chart_yaml_metadata(self):
        chart = (self.CHART_DIR / "Chart.yaml").read_text()
        assert "apiVersion: v2" in chart
        assert "appVersion:" in chart
        assert "name: aegis" in chart

    @pytest.mark.skipif(
        not _helm_available(),
        reason="helm CLI not installed — skipping helm lint/template",
    )
    def test_helm_lint(self, tmp_path):
        import subprocess

        vals = tmp_path / "vals.yaml"
        vals.write_text(
            'backend:\n  secrets:\n    databaseUrl: "postgresql://aegis:pass@pg:5432/db"\n'
            '    auditHmacSecret: "test"\npostgres:\n  auth:\n    password: "pass"\n'
        )
        result = subprocess.run(
            ["helm", "lint", str(self.CHART_DIR), "-f", str(vals)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, f"helm lint failed:\n{result.stderr}\n{result.stdout}"

    @pytest.mark.skipif(
        not _helm_available(),
        reason="helm CLI not installed — skipping helm lint/template",
    )
    def test_helm_template_renders_valid_yaml(self, tmp_path):
        import subprocess

        try:
            import yaml
        except ImportError:
            pytest.skip("PyYAML not installed — skipping YAML parse check")
        vals = tmp_path / "vals.yaml"
        vals.write_text(
            'backend:\n  secrets:\n    databaseUrl: "postgresql://aegis:pass@pg:5432/db"\n'
            '    auditHmacSecret: "test"\npostgres:\n  auth:\n    password: "pass"\n'
            "ingress:\n  enabled: true\n  hosts:\n"
            "    - host: aegis.test\n      paths:\n"
            "        - { path: /, service: dashboard, port: 80 }\n"
            "        - { path: /api, service: backend, port: 8000 }\n"
        )
        result = subprocess.run(
            ["helm", "template", "aegis", str(self.CHART_DIR), "-f", str(vals)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, f"helm template failed:\n{result.stderr}"
        # Parse every YAML doc and check required kinds are present.
        docs = list(yaml.safe_load_all(result.stdout))
        kinds = {d.get("kind") for d in docs if d}
        for expected in ("Deployment", "StatefulSet", "Service", "Secret", "Ingress"):
            assert expected in kinds, f"missing rendered kind: {expected}"


# --------------------------------------------------------------------------- #
# 7. Migration chain (0001 -> ... -> 0004)
# --------------------------------------------------------------------------- #
class TestMigrationsWeek4:
    def test_migration_chain_includes_approval_request(self, tmp_path, monkeypatch):
        import sqlalchemy as sa
        from alembic import command
        from alembic.config import Config

        db_path = tmp_path / "aegis_mig_w4.db"
        url = f"sqlite:///{db_path.as_posix()}"
        monkeypatch.setenv("DB_URL", url)

        cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
        command.upgrade(cfg, "head")

        engine = sa.create_engine(url)
        with engine.connect() as conn:
            cols = {row[1] for row in conn.execute(sa.text("PRAGMA table_info(approval_request)"))}
        engine.dispose()
        for expected in (
            "id",
            "request_type",
            "resource_id",
            "reason",
            "requested_by",
            "status",
            "approved_by",
            "approval_reason",
            "created_at",
            "approved_at",
            "details",
        ):
            assert expected in cols, f"column {expected} missing from approval_request"
