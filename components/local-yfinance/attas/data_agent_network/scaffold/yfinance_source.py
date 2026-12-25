"""The yfinance Data Source: Yahoo Finance's public data through the installed yfinance library.

Local yfinance (scripts/run_local_yfinance.py) runs it on its owner's computer, since Yahoo's terms don't allow serving
its data from a Retis server. It answers model requests from the Data Consultant's plans, which its Retis MAS Manager asks
for (planned_source.py). The hosted class, which also refreshes its catalog from yfinance's reference, is
scaffold/sources.py's.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping

from fastapi import HTTPException
from phemacast.data_source.endpoint_specs import EndpointExecutionResult, EndpointSpec
from phemacast.data_source.source import deep_merge, json_safe

from .planned_source import PlannedDataSource


# Yahoo fills a period in which a listing did not trade (an exchange holiday, a week of holidays) with a placeholder
# bar: volume 0, and open, high, low and close all the last close. It is not a session, so the source leaves it out of
# Ticker.history's reply before any mapping, and a backtest counts the exchange's sessions only. Volume 0 alone never
# marks one: indices, currencies and funds may report no volume at all (a fund's daily bar is its one price), so only a
# listing whose bars report traded volume loses such bars. Intraday bars stay as Yahoo gives them: Yahoo gives none
# for a closed day, and an intraday volume of 0 does not mean no trade (a session's opening bar has a price range and
# volume 0).
YAHOO_INTRADAY_INTERVALS = frozenset({"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h"})
YAHOO_BAR_PRICES = ("Open", "High", "Low", "Close")
YAHOO_BAR_EVENTS = ("Dividends", "Stock Splits", "Capital Gains")


def without_yahoo_placeholder_bars(frame: Any, interval: Any = "1d") -> Any:
    """A Ticker.history frame without the placeholder bars Yahoo gives periods without trading.

    A placeholder has volume 0, one price (open, high, low and close equal to a billionth: an adjusted frame scales
    them apart by a rounding) and no dividend or split. Anything else, such as a frame without these columns, is
    returned as it is.
    """
    if str(interval or "1d") in YAHOO_INTRADAY_INTERVALS:
        return frame
    columns = getattr(frame, "columns", None)
    if (
        columns is None
        or getattr(columns, "nlevels", 1) != 1
        or not {*YAHOO_BAR_PRICES, "Volume"} <= set(columns)
        or frame.empty
    ):
        return frame
    try:
        volume = frame["Volume"]
        if not (volume > 0).any():
            return frame  # no bar reports volume, so volume 0 says nothing about trading
        prices = frame[list(YAHOO_BAR_PRICES)]
        spread = prices.max(axis=1, skipna=False) - prices.min(axis=1, skipna=False)
        placeholder = (volume == 0) & (spread <= prices.abs().max(axis=1, skipna=False) * 1e-9)
        for name in YAHOO_BAR_EVENTS:
            if name in columns:
                placeholder &= frame[name].fillna(0) == 0
    except (TypeError, ValueError):
        return frame
    return frame[~placeholder] if placeholder.any() else frame


class YFinanceDataSource(PlannedDataSource):
    """YFinance source with a complete public API catalog and direct execution (Local yfinance runs it on its owner's
    computer; scaffold/sources.py has the hosted one, which also refreshes its catalog from yfinance's reference)."""

    MODEL_HISTORY = {"start": "start", "end": "end", "interval": "interval", "date_only": False, "default_interval": "1d",
                     "intervals": ("1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo", "3mo")}

    def source_profile(self) -> Mapping[str, Any]:
        configured = self._config_data.get("source_profile") if isinstance(self._config_data.get("source_profile"), Mapping) else {}
        return deep_merge(
            {
                "source_id": "yfinance",
                "source_name": "YFinance Data Source",
                "provider": "Yahoo Finance via yfinance",
                "description": "Documents the public yfinance API and executes supported library operations directly.",
                "connectivity": {
                    "status": "ready",
                    "transport": "python_library",
                    "pulse_name": "data_availability",
                    "authentication": "No user credential required; provider terms and limits apply.",
                    "configuration_required": [],
                    "notes": ["Live results remain provider- and symbol-dependent."],
                },
                # Yahoo does not say how late a market's prices are, so its rows and its stream never say live (D48).
                "data_mode": "delayed",
            },
            configured,
        )

    def stream_offer(self) -> Dict[str, Any]:
        """What its quotes stream offers this computer's Terminal (local_resources.py)."""
        from ..provider_runtime.yfinance import CAPABILITY
        return {"schemas": list(CAPABILITY["schemas"]), "transport": "local", "maxSymbols": CAPABILITY["maxSymbols"]}

    async def quote_stream(self, parameters: Mapping[str, Any], context: Mapping[str, Any]):
        """The quotes stream on this computer."""
        from ..provider_runtime.yfinance import SCHEMA, symbols, yahoo_events
        if set(parameters) - {"schema", "symbols", "sequence"}:
            raise HTTPException(422, "Unsupported stream parameters.")
        if parameters.get("schema") != SCHEMA:
            raise HTTPException(422, "Unsupported quote schema.")
        events = yahoo_events(symbols(parameters.get("symbols")), parameters.get("sequence"), models=self.planned_models)
        try:
            async for event in events:
                yield event
        finally:
            await events.aclose()

    def data_access_status(self) -> Dict[str, Any]:
        configured = self._configured_data_access()
        if configured is not None:
            return self._normalized_data_access(configured)
        return self._normalized_data_access(
            fetch_ready=True,
            attempt_ready=True,
            credential_required=False,
            credential_configured=False,
            verification="public",
            reason="The installed yfinance runtime can fetch public provider data without a user credential.",
        )

    def execute_endpoint(
        self,
        endpoint: EndpointSpec,
        parameters: Mapping[str, Any],
        auth_context: Mapping[str, Any],
    ) -> EndpointExecutionResult:
        del auth_context
        if not endpoint.executable:
            return EndpointExecutionResult(
                status="not_executable",
                endpoint_id=endpoint.endpoint_id,
                data_schema=endpoint.response_schema,
                cost=endpoint.cost,
                error="This documented yfinance operation is not enabled for direct execution.",
            )
        try:
            import yfinance as yf

            operation = endpoint.operation.removeprefix("yfinance.")
            call_parameters = dict(parameters)
            if "." not in operation:
                target = getattr(yf, operation)
                if operation == "download":
                    call_parameters.setdefault("progress", False)
                raw = target(**call_parameters)
            else:
                class_name, member_name = operation.split(".", 1)
                if class_name not in {"Ticker", "Tickers", "Market", "Search", "Lookup", "Sector", "Industry", "Calendars"}:
                    raise ValueError(f"Direct execution is not enabled for yfinance.{class_name}")
                constructor_keys = {
                    "Ticker": "symbol", "Tickers": "tickers", "Market": "market",
                    "Search": "query", "Lookup": "query", "Sector": "key", "Industry": "key",
                }
                constructor_key = constructor_keys.get(class_name)
                if constructor_key:
                    constructor_value = call_parameters.pop(constructor_key, "")
                    if not constructor_value:
                        raise ValueError(f"{constructor_key} is required")
                    instance = getattr(yf, class_name)(constructor_value)
                else:
                    constructor_parameters = {
                        name: call_parameters.pop(name)
                        for name in ("start", "end")
                        if name in call_parameters
                    }
                    instance = getattr(yf, class_name)(**constructor_parameters)
                target = getattr(instance, member_name)
                if callable(target):
                    raw = target(**call_parameters)
                else:
                    if call_parameters:
                        raise ValueError(f"{endpoint.operation} is a property and accepts no call parameters")
                    raw = target
            if operation == "Ticker.history":
                raw = without_yahoo_placeholder_bars(raw, call_parameters.get("interval", "1d"))
            if operation in ('Ticker.funds_data','Ticker.get_funds_data'):
                raw = {'top_holdings':json_safe(raw.top_holdings), 'description':str(raw.description or '')}
            normalized = json_safe(raw)
            data = normalized if isinstance(normalized, Mapping) else {"items": normalized}
            return EndpointExecutionResult(
                status="completed",
                endpoint_id=endpoint.endpoint_id,
                data=dict(data),
                data_schema=endpoint.response_schema,
                cost=endpoint.cost,
            )
        except Exception as exc:  # provider boundary
            return EndpointExecutionResult(
                status="failed",
                endpoint_id=endpoint.endpoint_id,
                data_schema=endpoint.response_schema,
                cost=endpoint.cost,
                error=str(exc),
            )
