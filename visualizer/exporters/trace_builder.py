#!/usr/bin/env python3
"""Strategy-agnostic trace builder (strategy-trace/v1) — Python stdlib only.

Exports self-contained trace files for Kinetic Strategy Visualizer (Tidepool):
  - visualizer/traces/<name>.trace.js (zero-server file:// delivery)
  - visualizer/traces/manifest.js (auto-updated registry)
  - optional .json file for drag-and-drop loading
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def assert_equity_parity(
    recorded_equity: list[float],
    frozen_equity: list[float],
    atol: float = 1e-6,
) -> None:
    """Parity rule: verify recorded equity matches canonical backtest engine within atol."""
    if len(recorded_equity) != len(frozen_equity):
        raise AssertionError(
            f"Equity length mismatch: recorded={len(recorded_equity)} vs frozen={len(frozen_equity)}"
        )
    for idx, (a, b) in enumerate(zip(recorded_equity, frozen_equity)):
        if not math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=atol):
            raise AssertionError(
                f"Equity parity breach at index {idx}: recorded={a} vs frozen={b} (atol={atol})"
            )


class TraceBuilder:
    """Fluent builder for the strategy-trace/v1 contract."""

    def __init__(
        self,
        trace_id: str,
        title: str,
        dates: list[str],
        subtitle: str = "",
        arena_layout: str = "auto",
        currency: str = "USD",
        source: str = "systematic-api-pipeline",
    ) -> None:
        if not dates:
            raise ValueError("dates[] must be non-empty")
        if arena_layout not in ("auto", "single"):
            raise ValueError("arena_layout must be 'auto' or 'single'")
        self.trace_id = trace_id
        self.dates = [str(d) for d in dates]
        self.meta: dict[str, Any] = {
            "id": trace_id,
            "title": title,
            "subtitle": subtitle,
            "arenaLayout": arena_layout,
            "currency": currency,
            "source": source,
            "generatedUtc": datetime.now(timezone.utc).isoformat(),
        }
        self.strategies: list[dict[str, Any]] = []
        self.assets: list[dict[str, Any]] = []
        self.weights: dict[str, list[float]] = {}
        self.trades: list[dict[str, Any]] = []
        self.regimes: list[dict[str, Any]] = []
        self.windows: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self.intel: dict[str, Any] = {}

    def set_intel(self, intel: dict[str, Any]) -> "TraceBuilder":
        self.intel = intel or {}
        return self

    def _check_len(self, seq: list[Any], name: str) -> None:
        if len(seq) != len(self.dates):
            raise ValueError(f"{name} length ({len(seq)}) must equal dates length ({len(self.dates)})")

    def add_strategy(
        self,
        strat_id: str,
        label: str,
        equity: list[float],
        is_primary: bool = False,
        is_benchmark: bool = False,
        frozen_equity: list[float] | None = None,
    ) -> "TraceBuilder":
        self._check_len(equity, f"strategy[{strat_id}].equity")
        eq = [round(float(x), 6) for x in equity]
        if frozen_equity is not None:
            assert_equity_parity(eq, frozen_equity)
        self.strategies.append({
            "id": strat_id,
            "label": label,
            "primary": bool(is_primary),
            "benchmark": bool(is_benchmark),
            "equity": eq,
        })
        return self

    def add_asset(
        self,
        symbol: str,
        group: str = "Growth",
        prices: list[float] | None = None,
        label: str | None = None,
    ) -> "TraceBuilder":
        item: dict[str, Any] = {
            "symbol": str(symbol).upper(),
            "group": group,
            "label": label or str(symbol).upper(),
        }
        if prices is not None:
            self._check_len(prices, f"asset[{symbol}].prices")
            item["prices"] = [round(float(p), 4) for p in prices]
        self.assets.append(item)
        return self

    def set_weights(self, weights_by_symbol: dict[str, list[float]]) -> "TraceBuilder":
        for sym, arr in weights_by_symbol.items():
            self._check_len(arr, f"weights[{sym}]")
            self.weights[str(sym).upper()] = [round(float(w), 4) for w in arr]
        return self

    def add_trade(
        self,
        i: int,
        symbol: str,
        side: str,
        notional: float,
        price: float,
        reason: str = "",
    ) -> "TraceBuilder":
        if not (0 <= int(i) < len(self.dates)):
            raise ValueError(f"trade index {i} out of bounds 0..{len(self.dates)-1}")
        self.trades.append({
            "i": int(i),
            "symbol": str(symbol).upper(),
            "side": str(side).upper(),
            "notional": round(float(notional), 2),
            "price": round(float(price), 4),
            "reason": str(reason),
        })
        return self

    def add_regime(
        self,
        regime_id: str,
        label: str,
        mood: str,
        spans: list[list[int]],
    ) -> "TraceBuilder":
        self.regimes.append({
            "id": regime_id,
            "label": label,
            "mood": mood,  # calm | expansion | caution | crisis
            "spans": [[int(a), int(b)] for a, b in spans],
        })
        return self

    def add_window(self, label: str, start: int, end: int, kind: str = "oos") -> "TraceBuilder":
        self.windows.append({
            "label": label,
            "start": int(start),
            "end": int(end),
            "kind": kind,
        })
        return self

    def add_event(self, i: int, title: str, detail: str = "", kind: str = "signal") -> "TraceBuilder":
        if 0 <= int(i) < len(self.dates):
            self.events.append({
                "i": int(i),
                "title": str(title),
                "detail": str(detail),
                "kind": str(kind),
            })
        return self

    def build(self) -> dict[str, Any]:
        if not self.strategies:
            raise ValueError("At least one strategy is required in strategies[]")
        if not any(s.get("primary") for s in self.strategies):
            self.strategies[0]["primary"] = True
        return {
            "schema": "strategy-trace/v1",
            "meta": self.meta,
            "dates": self.dates,
            "strategies": self.strategies,
            "assets": self.assets,
            "weights": self.weights,
            "trades": sorted(self.trades, key=lambda t: t["i"]),
            "regimes": self.regimes,
            "windows": self.windows,
            "events": sorted(self.events, key=lambda e: e["i"]),
            "intel": self.intel,
        }

    def write_trace_js(self, traces_dir: Path | str, also_json: bool = False) -> Path:
        payload = self.build()
        out_dir = Path(traces_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        js_path = out_dir / f"{self.trace_id}.trace.js"
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        js_content = (
            "// Auto-generated strategy-trace/v1 payload for zero-server file:// loading.\n"
            "window.__TIDEPOOL_TRACES__ = window.__TIDEPOOL_TRACES__ || [];\n"
            f"window.__TIDEPOOL_TRACES__.push({encoded});\n"
        )
        js_path.write_text(js_content, encoding="utf-8")
        if also_json:
            (out_dir / f"{self.trace_id}.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        update_manifest(out_dir)
        return js_path


def update_manifest(traces_dir: Path | str) -> Path:
    """Scan traces/*.trace.js and rewrite traces/manifest.js for zero-server index.html loading."""
    out_dir = Path(traces_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(p.name for p in out_dir.glob("*.trace.js"))
    manifest_path = out_dir / "manifest.js"
    manifest_content = (
        "// Auto-generated trace manifest for Tidepool Visualizer.\n"
        f"window.__TIDEPOOL_MANIFEST__ = {json.dumps(files, ensure_ascii=False)};\n"
    )
    manifest_path.write_text(manifest_content, encoding="utf-8")
    return manifest_path
