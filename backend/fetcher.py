"""Live data fetcher for ambient temperature (Open-Meteo) and grid demand proxy (NESO GB)."""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class LiveFetchError(RuntimeError):
    """Raised when live external data cannot be fetched or parsed."""


@dataclass(frozen=True)
class LiveSample:
    """Fetched (or cached/interpolated) live ambient temp and proxy load K."""

    ambient_temp: float
    load_pu: float
    demand_mw: float
    fetched_at: float
    cached: bool


class LiveDataFetcher:
    """Polls Open-Meteo and NESO GB CKAN API with rate-limit caching and interpolation.

    NOTE: NESO GB national grid demand is used strictly as a PROXY for transformer
    per-unit load K, linearly mapped into [k_min, k_max].
    """

    DEFAULT_OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
    DEFAULT_NESO_URL = "https://api.neso.energy/api/3/action/datastore_search"
    DEFAULT_NESO_RESOURCE_ID = "177f6fa4-ae49-4182-81ea-0c6b35f26ca6"

    def __init__(
        self,
        latitude: float | None = None,
        longitude: float | None = None,
        poll_interval_s: float = 60.0,
        demand_min_mw: float = 20000.0,
        demand_max_mw: float = 50000.0,
        k_min: float = 0.4,
        k_max: float = 1.1,
        timeout_s: float = 8.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.latitude = latitude if latitude is not None else float(os.getenv("TWINGUARD_LAT", "29.0222"))
        self.longitude = longitude if longitude is not None else float(os.getenv("TWINGUARD_LON", "79.4908"))
        self.poll_interval_s = max(60.0, poll_interval_s)  # Respect NESO 2 req/min datastore limit
        self.demand_min_mw = demand_min_mw
        self.demand_max_mw = demand_max_mw
        self.k_min = k_min
        self.k_max = k_max
        self.timeout_s = timeout_s
        self._client = client

        self._last_poll_ts: float | None = None
        self._prev_sample: tuple[float, float, float] | None = None  # (ts, ambient, demand_mw)
        self._curr_sample: tuple[float, float, float] | None = None

    def map_demand_to_load_pu(self, demand_mw: float) -> float:
        """Map GB grid demand [MW] to transformer per-unit load K (PROXY)."""
        span = max(1.0, self.demand_max_mw - self.demand_min_mw)
        norm = (demand_mw - self.demand_min_mw) / span
        norm_clamped = max(0.0, min(1.0, norm))
        return self.k_min + norm_clamped * (self.k_max - self.k_min)

    async def _fetch_open_meteo(self, client: httpx.AsyncClient) -> float:
        params: dict[str, Any] = {
            "latitude": self.latitude,
            "longitude": self.longitude,
            "current": "temperature_2m",
        }
        api_key = os.getenv("OPEN_METEO_API_KEY", "").strip()
        if api_key:
            params["apikey"] = api_key
        headers = {"User-Agent": "TwinGuard/1.0"}
        try:
            resp = await client.get(
                self.DEFAULT_OPEN_METEO_URL,
                params=params,
                headers=headers,
                timeout=self.timeout_s,
            )
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
            temp = data["current"]["temperature_2m"]
            return float(temp)
        except Exception as exc:
            logger.warning("Open-Meteo fetch failed (%s); attempting wttr.in fallback", exc)
            return await self._fetch_wttr_in(client, primary_error=str(exc))

    async def _fetch_wttr_in(self, client: httpx.AsyncClient, primary_error: str = "") -> float:
        url = f"https://wttr.in/{self.latitude},{self.longitude}?format=j1"
        headers = {"User-Agent": "curl/8.0.0"}
        try:
            resp = await client.get(url, headers=headers, timeout=self.timeout_s)
            resp.raise_for_status()
            data = resp.json()
            curr = data.get("current_condition", [{}])[0]
            if "temp_C" in curr:
                return float(curr["temp_C"])
            raise ValueError("No temp_C in wttr.in response")
        except Exception as wttr_exc:
            msg = f"Open-Meteo fetch failed ({primary_error}) and wttr.in fallback failed ({wttr_exc})" if primary_error else f"wttr.in fetch failed: {wttr_exc}"
            raise LiveFetchError(msg) from wttr_exc

    async def _fetch_neso_demand(self, client: httpx.AsyncClient) -> float:
        params = {
            "resource_id": os.getenv("NESO_RESOURCE_ID", self.DEFAULT_NESO_RESOURCE_ID),
            "limit": 5,
            "sort": "_id desc",
            "filters": '{"FORECAST_ACTUAL_INDICATOR":"A"}',
        }
        headers = {"User-Agent": "TwinGuard/1.0"}
        try:
            resp = await client.get(
                self.DEFAULT_NESO_URL,
                params=params,
                headers=headers,
                timeout=self.timeout_s,
            )
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
            if not data.get("success", False):
                raise LiveFetchError("NESO API returned success=false")
            records = data.get("result", {}).get("records", [])
            for rec in records:
                for key in ("ND", "TSD", "ENGLAND_WALES_DEMAND"):
                    val = rec.get(key)
                    if val is not None and float(val) > 0:
                        return float(val)
            # If no actual records found with filter, try first non-zero without filter
            if records:
                for key in ("ND", "TSD", "ENGLAND_WALES_DEMAND"):
                    if key in records[0] and records[0][key] is not None:
                        return float(records[0][key])
            raise LiveFetchError("NESO record missing demand column (ND/TSD)")
        except (httpx.HTTPError, KeyError, TypeError, ValueError, IndexError) as exc:
            raise LiveFetchError(f"NESO demand fetch failed: {exc}") from exc

    async def get_sample(self, now_ts: float | None = None) -> LiveSample:
        """Return live sample, polling at most every poll_interval_s and interpolating in between."""
        now = time.monotonic() if now_ts is None else now_ts

        if self._last_poll_ts is None or (now - self._last_poll_ts) >= self.poll_interval_s:
            owns_client = self._client is None
            client = self._client or httpx.AsyncClient()
            try:
                ambient = await self._fetch_open_meteo(client)
                demand_mw = await self._fetch_neso_demand(client)
            finally:
                if owns_client:
                    await client.aclose()

            self._prev_sample = self._curr_sample
            self._curr_sample = (now, ambient, demand_mw)
            self._last_poll_ts = now
            return LiveSample(
                ambient_temp=ambient,
                load_pu=self.map_demand_to_load_pu(demand_mw),
                demand_mw=demand_mw,
                fetched_at=now,
                cached=False,
            )

        assert self._curr_sample is not None
        curr_ts, curr_amb, curr_mw = self._curr_sample
        if self._prev_sample is not None:
            _, prev_amb, prev_mw = self._prev_sample
            alpha = min(1.0, max(0.0, (now - curr_ts) / self.poll_interval_s))
            ambient = prev_amb + alpha * (curr_amb - prev_amb)
            demand_mw = prev_mw + alpha * (curr_mw - prev_mw)
        else:
            ambient = curr_amb
            demand_mw = curr_mw

        return LiveSample(
            ambient_temp=ambient,
            load_pu=self.map_demand_to_load_pu(demand_mw),
            demand_mw=demand_mw,
            fetched_at=curr_ts,
            cached=True,
        )
