"""Plaza credential storage, for every agent that signs in to a Plaza.

Every agent keeps its own Plaza credentials (`prompits.agents.base`). Plaza keeps its agents' with the same class and
adds their sign-in history in `prompits.core.plaza_login_history`. It lives apart from Plaza's practice so that an
agent imports none of Plaza's own server code, and a package for people's own computers (a component, the MAS
Manager) carries none (AGENTS.md: a package carries only what its agent uses).
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from prompits.core.init_schema import plaza_credentials_table_schema
from prompits.core.pool import Pool


class PlazaCredentialStore:
    """
    Persistence adapter for Plaza credentials.

    This component isolates persistence mechanics from Plaza endpoint logic.
    """

    PLAZA_CREDENTIALS_TABLE = "plaza_credentials"

    def __init__(self, pool: Optional[Pool] = None):
        """Initialize the Plaza credential store."""
        self.pool = pool

    def _ensure_plaza_credentials_table(self):
        """Create credential table if needed."""
        if getattr(self, "_credentials_table_ensured", False):
            return
        if not self.pool:
            return
        if self.pool._TableExists(self.PLAZA_CREDENTIALS_TABLE):
            self._credentials_table_ensured = True
            return
        schema = plaza_credentials_table_schema()
        self.pool._CreateTable(self.PLAZA_CREDENTIALS_TABLE, schema)
        self._credentials_table_ensured = True

    @staticmethod
    def _normalize_plaza_url(plaza_url: Optional[str]) -> str:
        """Internal helper to normalize the Plaza URL."""
        return str(plaza_url or "").rstrip("/")

    @classmethod
    def _credential_row_id(
        cls,
        agent_name: Optional[str] = None,
        plaza_url: Optional[str] = None,
        agent_id: Optional[str] = None,
    ) -> str:
        """Internal helper for credential row ID."""
        normalized_plaza = cls._normalize_plaza_url(plaza_url)
        normalized_name = str(agent_name or "").strip()
        if normalized_name and normalized_plaza:
            return str(uuid.uuid5(uuid.NAMESPACE_URL, f"plaza-credentials:{normalized_name}:{normalized_plaza}"))
        return str(agent_id or normalized_name or "").strip()

    @classmethod
    def _legacy_credential_row_id(
        cls,
        agent_name: Optional[str] = None,
        plaza_url: Optional[str] = None,
        agent_id: Optional[str] = None,
    ) -> str:
        """Internal helper for legacy credential row ID."""
        normalized_plaza = cls._normalize_plaza_url(plaza_url)
        normalized_name = str(agent_name or "").strip()
        if normalized_name and normalized_plaza:
            return f"{normalized_name}:{normalized_plaza}"
        return str(agent_id or normalized_name or "").strip()

    def save(self, agent_name: str, agent_id: str, api_key: str, plaza_url: Optional[str] = None):
        """Save the value."""
        if not self.pool:
            return
        if not agent_name or not agent_id or not api_key:
            return
        self._ensure_plaza_credentials_table()
        normalized_plaza = self._normalize_plaza_url(plaza_url)
        row = {
            "id": self._credential_row_id(agent_name=agent_name, plaza_url=normalized_plaza, agent_id=agent_id),
            "agent_id": agent_id,
            "agent_name": agent_name,
            "api_key": api_key,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
        if normalized_plaza:
            row["plaza_url"] = normalized_plaza
        self.pool._Insert(self.PLAZA_CREDENTIALS_TABLE, row)

    @staticmethod
    def _parse_updated_at(value: Any) -> datetime:
        """Internal helper to parse the updated at."""
        if isinstance(value, datetime):
            return value
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                return datetime.fromtimestamp(0, tz=timezone.utc)
        return datetime.fromtimestamp(0, tz=timezone.utc)

    def load(
        self,
        agent_name: Optional[str] = None,
        agent_id: Optional[str] = None,
        plaza_url: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Load most recent credential record by `agent_id` or `agent_name`."""
        if not self.pool:
            return None
        if not agent_name and not agent_id:
            return None
        self._ensure_plaza_credentials_table()
        normalized_plaza = self._normalize_plaza_url(plaza_url)
        rows: List[Dict[str, Any]] = []
        if agent_name and normalized_plaza:
            row_id = self._credential_row_id(agent_name=agent_name, plaza_url=normalized_plaza, agent_id=agent_id)
            rows = self.pool._GetTableData(self.PLAZA_CREDENTIALS_TABLE, {"id": row_id}) or []
            if not rows:
                legacy_row_id = self._legacy_credential_row_id(
                    agent_name=agent_name,
                    plaza_url=normalized_plaza,
                    agent_id=agent_id,
                )
                rows = self.pool._GetTableData(self.PLAZA_CREDENTIALS_TABLE, {"id": legacy_row_id}) or []
            if not rows:
                rows = self.pool._GetTableData(
                    self.PLAZA_CREDENTIALS_TABLE,
                    {"agent_name": agent_name, "plaza_url": normalized_plaza},
                ) or []
        elif agent_id:
            rows = self.pool._GetTableData(self.PLAZA_CREDENTIALS_TABLE, {"agent_id": agent_id}) or []
        else:
            rows = self.pool._GetTableData(self.PLAZA_CREDENTIALS_TABLE, {"agent_name": agent_name}) or []
        if not rows and agent_id:
            rows = self.pool._GetTableData(self.PLAZA_CREDENTIALS_TABLE, {"agent_id": agent_id}) or []
        if not rows and agent_name:
            rows = self.pool._GetTableData(self.PLAZA_CREDENTIALS_TABLE, {"agent_name": agent_name}) or []
        if not rows:
            return None
        row = max(rows, key=lambda r: self._parse_updated_at(r.get("updated_at")))
        if row.get("agent_id") and row.get("api_key"):
            return {"agent_id": row["agent_id"], "api_key": row["api_key"]}
        return None

    def clear(self, agent_id: str, agent_name: str = "", plaza_url: Optional[str] = None):
        """Handle clear for the Plaza credential store."""
        if not self.pool:
            return
        if not agent_id:
            return
        self._ensure_plaza_credentials_table()
        normalized_plaza = self._normalize_plaza_url(plaza_url)
        row = {
            "id": self._credential_row_id(agent_name=agent_name, plaza_url=normalized_plaza, agent_id=agent_id),
            "agent_id": agent_id,
            "agent_name": agent_name,
            "api_key": "",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
        if normalized_plaza:
            row["plaza_url"] = normalized_plaza
        self.pool._Insert(self.PLAZA_CREDENTIALS_TABLE, row)
