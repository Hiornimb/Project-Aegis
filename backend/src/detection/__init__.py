# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Detection subpackage: advanced Shadow-AI heuristics."""

from src.detection.heuristic_scanner import (
    HeuristicFinding,
    scan_bom_for_shadow_ai,
    summarize_findings,
)

__all__ = ["HeuristicFinding", "scan_bom_for_shadow_ai", "summarize_findings"]
