# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Monitoring subpackage: Prometheus metrics registry."""

from src.monitoring.metrics import (
    observe_scan_duration,
    record_scan,
    registry,
    render,
    update_dashboard_state,
)

__all__ = [
    "observe_scan_duration",
    "record_scan",
    "registry",
    "render",
    "update_dashboard_state",
]
