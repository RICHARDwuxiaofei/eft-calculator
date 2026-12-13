"""Regression tests for the 2026-12-13 UI refinement and PvP catalog verification."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from test_sync import FakeAdapter

from tarkov_armor_sim.data import BUNDLED_CATALOG, Database
from tarkov_armor_sim.sync import DataSynchronizer, SnapshotStore
from tarkov_armor_sim.ui import MainWindow


def test_2026_12_13_pvp_catalog_metadata_and_fragmentation_filled() -> None:
    latest = BUNDLED_CATALOG["audit"]["latest_refresh"]
    assert latest["game_mode"] == "pvp-regular"
    assert latest["game_version"] == "1.3.5.1.48982"
    assert latest["primary_source"] == "Tarkov.dev regular (PvP)"
    assert BUNDLED_CATALOG["version"].startswith("tarkov.dev-")
    assert len(BUNDLED_CATALOG["ammo"]) == 200
    assert len(BUNDLED_CATALOG["armor"]) == 52
    assert all(item.get("fragmentation_chance") is not None for item in BUNDLED_CATALOG["ammo"])
    assert all("blunt_throughput" in item for item in BUNDLED_CATALOG["armor"])
    ammo_ids = {item["id"] for item in BUNDLED_CATALOG["ammo"]}
    armor_ids = {item["id"] for item in BUNDLED_CATALOG["armor"]}
    # Confirm newly included 40mm grenade, flare, 20x1mm disk, and helmet add-on plates
    assert "5656eb674bdc2d35148b457c" in ammo_ids  # 40mm VOG-25 grenade
    assert "62389ba9a63f32501b1b4451" in ammo_ids  # 26x75mm flare cartridge (Red)
    assert "6601546f86889319850bd566" in ammo_ids  # 20x1mm disk
    assert "5ea18c84ecf1982c7712d9a2" in armor_ids  # Diamond Age Bastion helmet armor plate
    assert "5c0e66e2d174af02a96252f4" in armor_ids  # Velocity Systems SLAAP Plate (Tan)
    conflict_ids = {item["id"] for item in BUNDLED_CATALOG["conflicts"]}
    assert "64b8f7b5389d7ffd620ccba2" in conflict_ids


def test_sync_preserves_previous_snapshot_on_windows_replace_oserror(tmp_path: Path, monkeypatch) -> None:
    store = SnapshotStore(tmp_path)
    first = asyncio.run(DataSynchronizer(store, (FakeAdapter(),)).sync(force=True))
    assert first.ok
    before_bytes = store.current_path.read_bytes()

    def blocked_replace(_src, _dst):
        raise PermissionError("Simulated locked file")

    monkeypatch.setattr(os, "replace", blocked_replace)
    second = asyncio.run(DataSynchronizer(store, (FakeAdapter(),)).sync(force=True))
    assert not second.ok
    assert store.current_path.read_bytes() == before_bytes
    assert store.read() is not None
    assert not list(tmp_path.glob("snapshot.pending.*.json"))


def test_compare_tab_sorts_by_penetration_desc_and_filters_caliber(qtbot, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("EFT_CALCULATOR_LANG", "zh_CN")
    window = MainWindow(Database(tmp_path / "compare.sqlite3"))
    qtbot.addWidget(window)
    window._choose_preset(0)
    window._refresh_compare()

    assert window.compare_table.rowCount() == 200
    first_pen = window.compare_table.item(0, 2).data(256)  # Qt.ItemDataRole.UserRole
    last_pen = window.compare_table.item(window.compare_table.rowCount() - 1, 2).data(256)
    assert first_pen >= last_pen
    assert first_pen > 80.0
    assert window.compare_table.item(0, 2).text().endswith("%")

    idx = window.compare_caliber.findData("__current__")
    window.compare_caliber.setCurrentIndex(idx)
    assert 0 < window.compare_table.rowCount() < 30
    for row in range(window.compare_table.rowCount()):
        assert window.compare_table.item(row, 1).text() == "5.56x45"
    window.close()


def test_inline_layer_switcher_and_plate_search_filter(qtbot, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("EFT_CALCULATOR_LANG", "zh_CN")
    window = MainWindow(Database(tmp_path / "layers.sqlite3"))
    qtbot.addWidget(window)
    window._choose_preset(0)  # 2 layers: ceramic plate + aramid liner

    buttons = window.inline_layer_group.buttons()
    assert len(buttons) == 2
    buttons[1].click()
    assert window.layer_table.currentRow() == 1
    assert "芳纶" in window.durability_label.text()

    window.plate_search_input.setText("Korund")
    assert window.plate_combo.count() >= 1
    for i in range(window.plate_combo.count()):
        text = window.plate_combo.itemText(i).casefold()
        assert "korund" in text or "刚玉" in text

    # Verify helmet add-on plate slot selects Bastion plate with HELMET type and Tarkov.dev blunt throughput
    window.plate_search_input.clear()
    helmet_carrier = window.carrier_combo.findData("helmet-addon")
    assert helmet_carrier >= 0
    window.carrier_combo.setCurrentIndex(helmet_carrier)
    assert window.plate_slot_combo.currentData() == "helmet"
    assert window.plate_combo.count() == 14
    assert window.plate_combo.currentData() == "5ea18c84ecf1982c7712d9a2"
    assert window.armor_type_group.checkedButton().property("armor_type") == "helmet"
    assert abs(window.manual_blunt.value() - 4.95) < 0.05
    window.close()


def test_english_summary_uses_ascii_period(qtbot, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("EFT_CALCULATOR_LANG", "en_US")
    window = MainWindow(Database(tmp_path / "en-summary.sqlite3"))
    qtbot.addWidget(window)
    window.shots.setValue(1)
    window._choose_preset(0)
    window._analyze()
    assert window.conclusion.text().endswith(".")
    assert "。" not in window.conclusion.text()
    window.close()
