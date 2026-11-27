"""Unit tests for asset registry and transformer config."""

from __future__ import annotations

import pytest

from backend.assets.transformer import TRANSFORMER_ASSET_ID, build_default_registry
from backend.registry import AssetConfig, PartConfig, SensorConfig


def test_default_registry_sensors_reference_existing_parts() -> None:
    registry = build_default_registry()
    registry.validate_all()

    tx = registry.get(TRANSFORMER_ASSET_ID)
    part_ids = {p.id for p in tx.parts}
    assert len(part_ids) == len(tx.parts)
    for sensor in tx.sensors:
        assert sensor.part_id in part_ids


def test_registry_rejects_unknown_part_reference() -> None:
    bad_asset = AssetConfig(
        id="bad-tx",
        name="Bad Transformer",
        asset_type="power_transformer",
        parts=[PartConfig("tank", "Tank", "Main tank")],
        sensors=[SensorConfig("temp", "nonexistent_part", "Temp", "degC", "simulated")],
    )
    with pytest.raises(ValueError, match="unknown part"):
        bad_asset.validate()
