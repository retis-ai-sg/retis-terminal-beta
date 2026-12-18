"""The base of a pulser that serves a data catalog.

CatalogPulser keeps the catalog entries a pulser was given (or its config's `data_catalog`), the pulses it supports and
the card's data-agent tags, and nothing else. A data source on its owner's computer derives from it.
DataAgentPulser (data_agent_pulser.py) adds the generic catalog pulses, their LLM answers and the browser editor.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Mapping, Optional

from phemacast.agents.pulser import ConfigInput, Pulser


class CatalogPulser(Pulser):
    """A pulser with a data catalog. It answers only the pulses its subclass does."""

    def __init__(
        self,
        config: Optional[ConfigInput] = None,
        *,
        name: str = "CatalogPulser",
        supported_pulses: Optional[List[Dict[str, Any]]] = None,
        data_catalog: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ):
        """Keep the catalog, then start the pulser with its supported pulses."""
        self.data_catalog = [copy.deepcopy(dict(entry)) for entry in data_catalog or [] if isinstance(entry, Mapping)]
        super().__init__(
            config=config,
            name=name,
            supported_pulses=supported_pulses,
            **kwargs,
        )
        self._apply_data_agent_config()

    def _apply_data_agent_config(self) -> None:
        """Load catalog entries from config after the base Pulser has normalized it."""
        config_catalog = self.config.get("data_catalog") or self.raw_config.get("data_catalog")
        if isinstance(config_catalog, list):
            self.data_catalog = [
                copy.deepcopy(dict(entry))
                for entry in config_catalog
                if isinstance(entry, Mapping)
            ]
        card = dict(self.agent_card or {})
        card["pit_type"] = "Pulser"
        card["role"] = card.get("role") or "pulser"
        card["description"] = card.get("description") or "Provides data-agent catalog discovery and recommendations."
        card["tags"] = self._merge_unique(card.get("tags"), ["data-agent", "pulser", "data"])
        self.agent_card = card

    @staticmethod
    def _merge_unique(*groups: Any) -> List[str]:
        """Merge tag-like values without duplicates."""
        merged: List[str] = []
        for group in groups:
            if not group:
                continue
            for item in group:
                value = str(item).strip()
                if value and value not in merged:
                    merged.append(value)
        return merged

    def fetch_pulse_payload(self, pulse_name: str, input_data: Dict[str, Any], pulse_definition: Dict[str, Any]) -> Dict[str, Any]:
        """Say that nothing here answers this pulse; a subclass answers its own first."""
        return {"error": f"Unsupported Data Agent pulse '{pulse_name}'.", "pulse_name": pulse_name}


__all__ = ["CatalogPulser"]
