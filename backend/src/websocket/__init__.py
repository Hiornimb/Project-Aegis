"""WebSocket subpackage for Project Aegis (real-time policy sync)."""
from src.websocket.policy_sync import ConnectionManager, policy_sync_endpoint

__all__ = ["ConnectionManager", "policy_sync_endpoint"]
