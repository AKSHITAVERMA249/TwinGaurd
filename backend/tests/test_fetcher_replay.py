"""Unit tests for LiveDataFetcher (caching, proxy mapping) and ETDatasetReplay."""

from __future__ import annotations

import asyncio
from pathlib import Path
import httpx
import pytest

from backend.fetcher import LiveDataFetcher
from backend.replay import ETDatasetReplay


def test_live_fetcher_rate_limit_cache_and_proxy_mapping() -> None:
    calls = {"open_meteo": 0, "neso": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if "open-meteo.com" in str(request.url):
            calls["open_meteo"] += 1
            return httpx.Response(200, json={"current": {"temperature_2m": 31.5}})
        calls["neso"] += 1
        return httpx.Response(
            200,
            json={"success": True, "result": {"records": [{"ND": 35000.0}]}},
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            fetcher = LiveDataFetcher(client=client, poll_interval_s=60.0)
            s1 = await fetcher.get_sample(now_ts=100.0)
            assert not s1.cached
            assert s1.ambient_temp == pytest.approx(31.5)
            # 35000 is midpoint of [20000, 50000] -> midpoint of [0.4, 1.1] = 0.75
            assert s1.load_pu == pytest.approx(0.75)

            # Within 60s -> cached, no new HTTP calls
            s2 = await fetcher.get_sample(now_ts=130.0)
            assert s2.cached
            assert calls["open_meteo"] == 1
            assert calls["neso"] == 1

    asyncio.run(run())


def test_replay_csv_and_mae(tmp_path: Path) -> None:
    csv_file = tmp_path / "ETTh1.csv"
    csv_file.write_text(
        "date,HUFL,HULL,MUFL,MULL,LUFL,LULL,OT\n"
        "2016-07-01 00:00:00,10.0,2.0,5.0,1.0,2.0,1.0,30.5\n"
        "2016-07-01 01:00:00,20.0,3.0,6.0,1.0,2.0,1.0,32.5\n",
        encoding="utf-8",
    )
    replay = ETDatasetReplay(csv_path=csv_file, nominal_hufl=20.0)
    assert replay.csv_loaded
    r1 = replay.next_sample()
    assert r1.from_csv
    assert r1.load_pu == pytest.approx(0.5)
    assert r1.real_oil_temp == pytest.approx(30.5)

    mae = replay.record_model_oil_temp(32.5, 30.5)
    assert mae == pytest.approx(2.0)
