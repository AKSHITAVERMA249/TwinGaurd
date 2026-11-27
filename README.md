# TwinGuard

Interactive 3D digital twin for electrical assets (33/11 kV ONAN power transformer).

## Quickstart (3 Commands)
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/download_ett.py
.venv/bin/uvicorn backend.main:app --reload
```

Run tests anytime with:
```bash
.venv/bin/pytest -v
```

## Live Mode Load Proxy Note
In `live` mode, ambient temperature is fetched from **Open-Meteo** (default location: Pantnagar) and transformer per-unit load `K` is **proxied** from the **NESO GB National Demand API** (linearly mapped into `[0.4, 1.1]` p.u., polled every 60 s and interpolated). This is a public-data proxy, not a physical CT measurement.

## ETT Dataset Replay (`ETTh1.csv`)
Download the dataset locally using `scripts/download_ett.py` (not committed to git). If `data/ETTh1.csv` is missing, replay mode falls back to a synthetic diurnal curve and labels readings `SIMULATED`.

**Citation & License**: Zhou et al., *"Informer: Beyond Efficient Transformer for Long Sequence Time-Series Forecasting"* (AAAI 2021), [ETDataset](https://github.com/zhouhaoyi/ETDataset) (Apache-2.0 License).

## 3D Model Attribution
See [docs/credits.md](docs/credits.md) for the CC-BY-4.0 attribution for the 3D transformer model.
