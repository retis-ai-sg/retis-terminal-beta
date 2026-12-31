"""The tables an agent keeps: its Plaza credentials and its practices.

Plaza's own tables are in `prompits.core.plaza_schema`.
"""

from __future__ import annotations

from typing import Any, Dict

from prompits.core.schema import TableSchema


def plaza_credentials_schema_dict() -> Dict[str, Any]:
    """Handle Plaza credentials schema dict."""
    return {
        "name": "plaza_credentials",
        "description": "Persisted Plaza credentials by agent and plaza URL",
        "primary_key": ["id"],
        "rowSchema": {
            "id": {"type": "string"},
            "plaza_url": {"type": "string"},
            "agent_id": {"type": "string"},
            "agent_name": {"type": "string"},
            "api_key": {"type": "string"},
            "updated_at": {"type": "datetime"},
        },
    }


def agent_practices_schema_dict() -> Dict[str, Any]:
    """Handle agent practices schema dict."""
    return {
        "name": "agent_practices",
        "description": "Persisted practice metadata by agent and practice id",
        "primary_key": ["id"],
        "rowSchema": {
            "id": {"type": "string"},
            "agent_name": {"type": "string"},
            "practice_id": {"type": "string"},
            "practice_name": {"type": "string"},
            "practice_description": {"type": "string"},
            "practice_data": {"type": "json"},
            "is_deleted": {"type": "boolean"},
            "updated_at": {"type": "datetime"},
        },
    }


def plaza_credentials_table_schema() -> TableSchema:
    """Return the Plaza credentials table schema."""
    return TableSchema(plaza_credentials_schema_dict())


def agent_practices_table_schema() -> TableSchema:
    """Return the agent practices table schema."""
    return TableSchema(agent_practices_schema_dict())
