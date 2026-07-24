# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

# =============================================================================
# Project Aegis — OPA/Rego governance policies (GitOps).
#
# This bundle is the source of truth for governance decisions when OPA is
# enabled. It is loaded from Git (`OPA_POLICY_PATH`) on backend startup and
# re-synced periodically (`OPA_SYNC_INTERVAL`). When the `opa` binary is not
# installed, `backend/src/policy_engine/opa_evaluator.py` falls back to a
# built-in pure-Python interpreter that implements the same decision rules.
#
# Input shape (the MLBOM-derived workload context):
#   {
#     "model_name": "vLLM",
#     "framework": "vllm",
#     "workload_name": "default/llama-server",
#     "cluster_name": "kind-aegis",
#     "container_image": "aegis/llama:0.1",
#     "has_governance_policy": false,
#     "gpu_spike": false,
#     "has_unauthorized_oauth_token": false,
#     "is_known_shadow_image": false
#   }
#
# Decision shape:
#   { "action": "allow" | "block" | "mask", "reason": "..." }
# =============================================================================

package aegis

# Default decision: allow (fail-open) when nothing matches.
default allow = true
default decision = { "action": "allow", "reason": "No Rego rule matched; defaulting to allow." }

# ---------------------------------------------------------------------------
# Block unauthorized inference servers (vLLM, Triton) that are not explicitly
# approved.
# ---------------------------------------------------------------------------
block_unauthorized_servers if {
    input.model_name in {"vLLM", "Triton"}
    not input.has_governance_policy
}

# ---------------------------------------------------------------------------
# Block known Shadow-AI container images.
# ---------------------------------------------------------------------------
block_shadow_image if {
    input.is_known_shadow_image
}

# ---------------------------------------------------------------------------
# Mask workloads exhibiting a sudden GPU spike (possible unsanctioned
# training) pending human review.
# ---------------------------------------------------------------------------
mask_gpu_spike if {
    input.gpu_spike
}

# ---------------------------------------------------------------------------
# Block workloads with unauthorized OAuth tokens in their secrets.
# ---------------------------------------------------------------------------
block_unauthorized_oauth if {
    input.has_unauthorized_oauth_token
}

# ---------------------------------------------------------------------------
# Allow explicitly approved open-weight models.
# ---------------------------------------------------------------------------
allow_approved_models if {
    input.model_name in {"llama3", "mistral"}
}

# ---------------------------------------------------------------------------
# Decision assembly — precedence: block > mask > allow.
# ---------------------------------------------------------------------------
decision := result if {
    result := { "action": "block", "reason": "Unauthorized inference server without a governing policy." }
    block_unauthorized_servers
}

decision := result if {
    result := { "action": "block", "reason": "Known Shadow-AI container image detected." }
    block_shadow_image
    not block_unauthorized_servers
}

decision := result if {
    result := { "action": "block", "reason": "Unauthorized OAuth token detected in workload secrets." }
    block_unauthorized_oauth
    not block_unauthorized_servers
    not block_shadow_image
}

decision := result if {
    result := { "action": "mask", "reason": "Sudden GPU usage spike detected; pending human review." }
    mask_gpu_spike
    not block_unauthorized_servers
    not block_shadow_image
    not block_unauthorized_oauth
}

decision := result if {
    result := { "action": "allow", "reason": "Approved open-weight model." }
    allow_approved_models
    not block_unauthorized_servers
    not block_shadow_image
    not block_unauthorized_oauth
    not mask_gpu_spike
}
