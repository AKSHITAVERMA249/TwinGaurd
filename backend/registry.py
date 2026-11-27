"""Asset-agnostic registry for TwinGuard electrical assets."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

SourceType = Literal["computed", "live", "replay", "simulated"]


@dataclass(frozen=True)
class PartConfig:
    """Physical/logical sub-assembly of an electrical asset (maps to 3D mesh group)."""

    id: str
    name: str
    description: str
    parent_id: str | None = None


@dataclass(frozen=True)
class SensorConfig:
    """Monitored quantity attached to a specific asset part."""

    id: str
    part_id: str
    name: str
    unit: str
    source_type: SourceType
    warning: float | None = None
    critical: float | None = None
    hysteresis: float = 0.0
    source_note: str = ""


@dataclass(frozen=True)
class ScenarioConfig:
    """Fault-injection scenario definition."""

    id: str
    name: str
    description: str
    target_parts: list[str] = field(default_factory=list)
    target_sensors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AssetConfig:
    """Complete config-driven definition of a monitored electrical asset."""

    id: str
    name: str
    asset_type: str
    status: Literal["active", "coming_soon"] = "active"
    parts: list[PartConfig] = field(default_factory=list)
    sensors: list[SensorConfig] = field(default_factory=list)
    scenarios: list[ScenarioConfig] = field(default_factory=list)

    def validate(self) -> None:
        """Verify structural integrity: unique IDs and valid sensor->part references."""
        part_ids: set[str] = set()
        for part in self.parts:
            if part.id in part_ids:
                raise ValueError(f"Duplicate part id '{part.id}' in asset '{self.id}'")
            part_ids.add(part.id)

        sensor_ids: set[str] = set()
        for sensor in self.sensors:
            if sensor.id in sensor_ids:
                raise ValueError(f"Duplicate sensor id '{sensor.id}' in asset '{self.id}'")
            if sensor.part_id not in part_ids:
                raise ValueError(
                    f"Sensor '{sensor.id}' in asset '{self.id}' references unknown part '{sensor.part_id}'"
                )
            sensor_ids.add(sensor.id)

    def part_map(self) -> dict[str, PartConfig]:
        return {p.id: p for p in self.parts}

    def sensor_map(self) -> dict[str, SensorConfig]:
        return {s.id: s for s in self.sensors}


class AssetRegistry:
    """Registry holding all configured assets."""

    def __init__(self) -> None:
        self._assets: dict[str, AssetConfig] = {}

    def register(self, asset: AssetConfig) -> None:
        asset.validate()
        if asset.id in self._assets:
            raise ValueError(f"Asset '{asset.id}' is already registered")
        self._assets[asset.id] = asset

    def get(self, asset_id: str) -> AssetConfig:
        if asset_id not in self._assets:
            raise KeyError(f"Unknown asset '{asset_id}'")
        return self._assets[asset_id]

    def list_assets(self) -> list[AssetConfig]:
        return list(self._assets.values())

    def validate_all(self) -> None:
        for asset in self._assets.values():
            asset.validate()
