"""
Pulser logic for `phemacast.practices.pulser`.

Phemacast assembles pulse inputs, phemas, and castrs into rendered research artifacts
and interactive tooling. Within Phemacast, the practices package connects domain
behavior to the underlying Prompits runtime.

Core types exposed here include `GetPulseDataPractice` and `QuotePulseDataPractice`, which
carry the main behavior or state managed by this module.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from starlette.concurrency import run_in_threadpool

from prompits.agents.base import BaseAgent
from prompits.core.message import Message
from prompits.core.practice import Practice


class GetPulseDataPractice(Practice):
    """Expose `agent.get_pulse_data()` as a mounted callable practice."""

    def __init__(self):
        """Initialize the get pulse data practice."""
        super().__init__(
            name="Get Pulse Data",
            description="Fetch or transform pulse payloads for the agent's supported pulses.",
            id="get_pulse_data",
            tags=["pulser", "pulse", "data"],
            examples=["POST /get_pulse_data {'pulse_name': 'last_price', 'params': {'symbol': 'AAPL'}}"],
            inputModes=["http-post", "json"],
            outputModes=["json"],
            parameters={},
        )

    def bind(self, agent):
        """Bind the value."""
        super().bind(agent)
        from phemacast.core.pulse_observability import register_pulse_panel
        register_pulse_panel(agent)
        # Instrument other pulse-capable actors (including Phemars) at the
        # owning layer, so BaseAgent remains unaware of pulse concepts.
        method = getattr(agent, "get_pulse_data", None)
        if method and hasattr(method, "__func__") and not getattr(method, "_pulse_observed", False):
            from types import MethodType
            from phemacast.core.pulse_observability import observed_pulse
            agent.get_pulse_data = MethodType(observed_pulse(method.__func__), agent)
        supported_pulses = getattr(agent, "supported_pulses", [])
        self.parameters = {
            "pulse_name": {
                "type": "string",
                "description": "Optional pulse identifier. Defaults to the pulser's primary pulse.",
                "enum": [pulse.get("name") for pulse in supported_pulses if pulse.get("name")],
            },
            "pulse_address": {
                "type": "string",
                "description": "Optional pulse address override.",
            },
            "params": getattr(agent, "input_schema", {}) or {"type": "object"},
        }

    def mount(self, app):
        """Mount the value."""
        router = APIRouter()

        @router.post(self.path)
        async def get_pulse_data(message: Message):
            """Route handler for POST requests."""
            content = message.content or {}
            if not isinstance(content, dict):
                raise HTTPException(status_code=400, detail="Pulser content must be a JSON object.")
            # A `_caller` in the body is only the caller's claim, also when it holds a call grant for this agent. The
            # verified one comes through /use_practice (enterprise agent security, S0).
            return await run_in_threadpool(self.execute, **BaseAgent._without_caller_claims(content))

        app.include_router(router)

    def execute(self, **kwargs) -> Any:
        """Handle execute for the get pulse data practice."""
        if not self.agent:
            raise RuntimeError("GetPulseDataPractice is not bound to an agent.")

        caller_context = kwargs.get("_caller")
        input_data = kwargs.get("input_data")
        if input_data is None:
            input_data = kwargs.get("params")
        if input_data is None:
            input_data = {
                key: value
                for key, value in kwargs.items()
                if key not in {"pulse_name", "pulse_address", "output_schema"}
            }

        if isinstance(input_data, dict) and isinstance(caller_context, dict):
            enriched_input = dict(input_data)
            enriched_input.setdefault("_caller", dict(caller_context))
            input_data = enriched_input

        return self.agent.get_pulse_data(
            input_data=input_data or {},
            pulse_name=kwargs.get("pulse_name"),
            pulse_address=kwargs.get("pulse_address"),
            output_schema=kwargs.get("output_schema"),
        )


class QuotePulseDataPractice(Practice):
    """Expose `agent.quote_pulse_data()` as a mounted callable practice."""

    def __init__(self):
        """Initialize the quote pulse data practice."""
        super().__init__(
            name="Quote Pulse Data",
            description="Quote Plaza point cost and expiry for a pulse payload request.",
            id="quote_pulse_data",
            tags=["pulser", "pulse", "quote", "billing"],
            examples=[
                "POST /quote_pulse_data {'pulse_name': 'last_price', 'params': {'symbol': 'AAPL'}, 'ttl_seconds': 86400}"
            ],
            inputModes=["http-post", "json"],
            outputModes=["json"],
            parameters={},
        )

    def bind(self, agent):
        """Bind the value."""
        super().bind(agent)
        supported_pulses = getattr(agent, "supported_pulses", [])
        self.parameters = {
            "pulse_name": {
                "type": "string",
                "description": "Optional pulse identifier. Defaults to the pulser's primary pulse.",
                "enum": [pulse.get("name") for pulse in supported_pulses if pulse.get("name")],
            },
            "pulse_address": {
                "type": "string",
                "description": "Optional pulse address override.",
            },
            "ttl_seconds": {
                "type": "integer",
                "description": "Caller-defined quote lifetime in seconds.",
            },
            "params": getattr(agent, "input_schema", {}) or {"type": "object"},
        }

    def mount(self, app):
        """Mount the value."""
        router = APIRouter()

        @router.post(self.path)
        async def quote_pulse_data(message: Message):
            """Route handler for POST requests."""
            content = message.content or {}
            if not isinstance(content, dict):
                raise HTTPException(status_code=400, detail="Pulser quote content must be a JSON object.")
            return await run_in_threadpool(self.execute, **BaseAgent._without_caller_claims(content))

        app.include_router(router)

    def execute(self, **kwargs) -> Any:
        """Handle execute for the quote pulse data practice."""
        if not self.agent:
            raise RuntimeError("QuotePulseDataPractice is not bound to an agent.")

        input_data = kwargs.get("input_data")
        if input_data is None:
            input_data = kwargs.get("params")
        if input_data is None:
            input_data = {
                key: value
                for key, value in kwargs.items()
                if key not in {"pulse_name", "pulse_address", "output_schema", "ttl_seconds", "quote_id"}
            }

        return self.agent.quote_pulse_data(
            input_data=input_data or {},
            pulse_name=kwargs.get("pulse_name"),
            pulse_address=kwargs.get("pulse_address"),
            ttl_seconds=kwargs.get("ttl_seconds"),
            quote_id=kwargs.get("quote_id"),
        )
