"""ETT dataset (ETTh1/ETTm1) replay loader with model vs real oil-temp MAE tracking."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ReplaySample:
    """Single row from ETT replay (or fallback profile if CSV not downloaded)."""

    timestamp_str: str
    load_pu: float
    real_oil_temp: float
    ambient_temp: float
    from_csv: bool


class ETDatasetReplay:
    """Replays ETTh1/ETTm1 rows and tracks MAE between modeled top-oil and real OT."""

    def __init__(
        self,
        csv_path: str | Path = "data/ETTh1.csv",
        nominal_hufl: float = 20.0,
        default_ambient: float = 25.0,
    ) -> None:
        self.csv_path = Path(csv_path)
        self.nominal_hufl = max(1e-3, nominal_hufl)
        self.default_ambient = default_ambient
        self._rows: list[ReplaySample] = []
        self._index = 0
        self._err_sum = 0.0
        self._err_count = 0
        self.csv_loaded = False
        self._load()

    def _load(self) -> None:
        if not self.csv_path.exists():
            self.csv_loaded = False
            return

        rows: list[ReplaySample] = []
        with self.csv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    hufl = float(row["HUFL"])
                    ot = float(row["OT"])
                except (KeyError, TypeError, ValueError):
                    continue
                k = max(0.15, min(1.4, abs(hufl) / self.nominal_hufl))
                rows.append(
                    ReplaySample(
                        timestamp_str=row.get("date", ""),
                        load_pu=k,
                        real_oil_temp=ot,
                        ambient_temp=self.default_ambient,
                        from_csv=True,
                    )
                )
        if rows:
            self._rows = rows
            self.csv_loaded = True

    def next_sample(self) -> ReplaySample:
        """Return next replay sample, wrapping around at end of file."""
        if self._rows:
            sample = self._rows[self._index % len(self._rows)]
            self._index += 1
            return sample

        # Deterministic synthetic ETT-shaped fallback when ETTh1.csv is not yet downloaded
        i = self._index
        self._index += 1
        phase = (i % 24) / 24.0 * 2.0 * math.pi
        load_pu = 0.68 + 0.24 * math.sin(phase)
        ambient = self.default_ambient + 4.0 * math.sin(phase - 0.5)
        real_ot = ambient + 26.0 + 14.0 * (load_pu ** 1.6)
        return ReplaySample(
            timestamp_str=f"synthetic-step-{i}",
            load_pu=load_pu,
            real_oil_temp=real_ot,
            ambient_temp=ambient,
            from_csv=False,
        )

    def record_model_oil_temp(self, modeled_top_oil: float, real_oil_temp: float) -> float:
        """Record absolute error and return cumulative MAE [degC]."""
        self._err_sum += abs(modeled_top_oil - real_oil_temp)
        self._err_count += 1
        return self.get_mae() or 0.0

    def get_mae(self) -> float | None:
        if self._err_count == 0:
            return None
        return self._err_sum / self._err_count
