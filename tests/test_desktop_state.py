import pytest
from PySide6.QtCore import Qt

from tarkov_armor_sim.data import Database
from tarkov_armor_sim.ui import MainWindow


@pytest.fixture
def window(qtbot, tmp_path):
    w = MainWindow(Database(tmp_path / "desktop.sqlite3"))
    qtbot.addWidget(w)
    return w


def test_render_and_search_do_not_change_selection_or_cancel_a_result(window):
    w = window
    w._choose_preset(0)
    w.shots.setValue(1)
    w._analyze()
    result, generation = w.current_result, w._generation
    assert result is not None
    w._refresh_icon_views()
    w._refresh_ammo()
    assert w._generation == generation
    assert w.current_result is result


def test_favorites_stay_filtered_and_select_the_displayed_id(window):
    w = window
    original = w.selected_ammo.id
    other = next(item for item in reversed(w.ammo_items) if item.id != original)
    w.database.set_favorite(other.id, True)
    w._open_ammo_search(favorites=True)
    assert w.selected_ammo.id == original
    assert w.ammo_list.count() == len(w.ammo_items) == 1
    assert len(w.ammo_choice_group.buttons()) == 1
    w._refresh_icon_views()
    assert w.ammo_list.count() == 1
    assert w.ammo_list.item(0).data(Qt.ItemDataRole.UserRole) == other.id
    w.ammo_list.setCurrentRow(0)
    assert w.selected_ammo.id == other.id
    w.search_input.setText("not-in-the-catalogue-99999999")
    assert w.ammo_list.count() == 0
    w.search_input.clear()
    assert w.ammo_list.count() == 1
    w.search_dialog.reject()
    w._open_ammo_search()
    assert w.ammo_list.count() > 1
    w.search_dialog.reject()


class DeferredPool:
    def __init__(self):
        self.workers = []

    def start(self, worker):
        self.workers.append(worker)


@pytest.mark.parametrize("target", ["single", "empty", "close"])
def test_cancelled_worker_cannot_leave_progress_stuck(window, target):
    w = window
    w.thread_pool = DeferredPool()
    w._choose_preset(0)
    w._run_simulation()
    pending = w.worker
    assert pending is not None and not w.simulate_button.isEnabled()
    if target == "single":
        w.shots.setValue(1)
        w._analyze()
    elif target == "empty":
        w._reset_armor()
    else:
        w.distance.setValue(100)
        w.close()
        assert not w._analysis_timer.isActive()
    status = w.status.text()
    pending.signals.error.emit("stale error")
    pending.signals.finished.emit()
    assert pending.cancelled and w.worker is None
    assert w.progress.isHidden() and w.simulate_button.isEnabled()
    assert not w._running_workers
    assert w.status.text() == status


def test_late_finish_never_unlocks_a_newer_job(window):
    w = window
    w.thread_pool = DeferredPool()
    w._choose_preset(0)
    w._run_simulation()
    stale = w.worker
    w.distance.setValue(77)
    w._run_simulation()
    current = w.worker
    stale.signals.finished.emit()
    assert w.worker is current and not w.simulate_button.isEnabled()
    assert not w.progress.isHidden()
    current.signals.finished.emit()
    assert w.worker is None and w.simulate_button.isEnabled()
    assert not w._running_workers


def test_sync_keeps_custom_values_and_updates_a_filtered_out_selection(window, monkeypatch):
    from dataclasses import replace

    w = window
    new = replace(w.selected_ammo, source_version="updated")
    w.global_search.setText("not-in-the-catalogue-99999999")
    monkeypatch.setattr(w.database, "apply_ammo_snapshot", lambda snapshot: None)
    monkeypatch.setattr(w.database, "all_ammo", lambda: [new])
    w._apply_snapshot({"snapshot_id": "updated"})
    assert w.selected_ammo == new
    w._apply_custom_ammo()
    override = w.selected_ammo
    w._apply_snapshot({"snapshot_id": "updated"})
    assert w.selected_ammo == override


def test_missing_cache_after_sync_does_not_claim_success(window, monkeypatch):
    from types import SimpleNamespace

    w = window
    monkeypatch.setattr(w, "_cache_store", lambda: SimpleNamespace(read=lambda: None))
    w._sync_finished(SimpleNamespace(ok=True, message="success"))
    assert w.sync_button.isEnabled()
    assert w.sync_worker is None
    assert w.sync_button.text() == w._t("数据 · 保留旧版")
    assert w.status.text() != "success"
