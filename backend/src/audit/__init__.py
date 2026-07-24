# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Audit subpackage: tamper-evident hash-chain logic for the audit trail."""

from src.audit.chain import (
    GENESIS_HASH,
    ChainVerification,
    append_to_chain,
    compute_hash,
    get_last_hash,
    verify_chain,
)

__all__ = [
    "GENESIS_HASH",
    "ChainVerification",
    "append_to_chain",
    "compute_hash",
    "get_last_hash",
    "verify_chain",
]
