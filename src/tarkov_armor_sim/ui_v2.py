from __future__ import annotations

import logging
import os
from dataclasses import asdict, replace
from pathlib import Path

import pyqtgraph as pg
from PySide6.QtCore import (
    QObject,
    QRunnable,
    QSettings,
    QSignalBlocker,
    QSize,
    QStringListModel,
    Qt,
    QThreadPool,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QImage,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from tarkov_sim_core.rulesets import MATERIAL_DESTRUCTIBILITY

from .calibers import display_caliber
from .data import (
    ARMOR_CARRIERS,
    ARMOR_PLATES,
    ARMOR_SLOT_NAMES,
    BUNDLED_CATALOG,
    DATA_VERSION,
    LEGACY_AMMO_IDS,
    Database,
    armor_plate_by_id,
    default_armor_presets,
    default_database_path,
)
from .i18n import I18n
from .models import Ammo, ArmorLayer, ArmorLayerType, ArmorMaterial, BodyPart, ShotScenario
from .rulesets import CurrentApproximation, ExperimentalRuleset
from .services import export_csv, export_json, result_summary
from .sync import SnapshotStore, run_sync
from .worker import SimulationWorker

LOGGER = logging.getLogger(__name__)
RESOURCE_ROOT = Path(__file__).resolve().parent / "resources"


def resource_path(*parts: str) -> Path:
    return RESOURCE_ROOT.joinpath(*parts)


STYLE = """
QWidget { background: #0e1217; color: #e8ecf0; font-size: 13px; }
QLabel { background: transparent; }
QMainWindow, QDialog { background: #0b0f14; }
QFrame#railSection { background: #131820; border: 1px solid #202833; border-radius: 8px; }
QFrame#card { background: #131820; border: 1px solid #222a35; border-radius: 8px; }
QFrame#hero { background: #151c25; border: 1px solid #353022; border-left: 3px solid #dfb45b; border-radius: 8px; }
QFrame#metricCard { background: #131921; border: 1px solid #1f2732; border-radius: 7px; }
QFrame#divider { background: #202833; max-height: 1px; min-height: 1px; border: none; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
  background: #0b0f14; border: 1px solid #2b3542; border-radius: 6px; padding: 5px 8px; min-height: 20px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: #cca24e; }
QListWidget, QTableWidget {
  background: #0d1218; border: 1px solid #1f2732; border-radius: 6px; gridline-color: #1b222c;
  alternate-background-color: #111720; selection-background-color: #252f3d; selection-color: #f4f6f8;
}
QHeaderView::section {
  background: #131921; color: #95a2b0; border: none; border-bottom: 1px solid #252e3a;
  padding: 6px 8px; font-weight: 700; font-size: 12px;
}
QTableWidget::item { padding: 4px 8px; border: none; outline: 0; }
QTableWidget::item:selected { background: #252f3d; color: #f4f6f8; }
QTableWidget { outline: 0; }
QListWidget::item { padding: 6px 8px; border-bottom: 1px solid #171e27; }
QListWidget::item:selected { background: #222c38; color: #f7f9fb; }
QPushButton {
  background: #1c232d; border: 1px solid #2d3744; border-radius: 6px; padding: 5px 10px;
  color: #e4e9ee;
}
QPushButton:hover { background: #26303d; border-color: #414f61; }
QPushButton:checked, QPushButton#primary {
  background: #cca24e; border-color: #dfb45b; color: #0d1116; font-weight: 700;
}
QPushButton#primary:hover { background: #dab15d; }
QPushButton#ghost { background: transparent; border: 1px solid #252f3b; color: #b7c2cd; padding: 4px 8px; }
QPushButton#ghost:hover { background: #192029; color: #edf1f5; }
QPushButton#link {
  background: transparent; border: none; color: #9aa7b5; text-align: left; padding: 3px 2px;
}
QPushButton#link:hover { color: #e5be6d; }
QPushButton#chip {
  background: #161c24; border: 1px solid #28323e; border-radius: 6px; padding: 4px 8px; font-size: 12px; font-weight: 600;
}
QPushButton#chip:hover { background: #212a36; border-color: #3d4b5c; }
QPushButton#chip:checked { background: #cca24e; border-color: #dfb45b; color: #0d1116; font-weight: 600; }
QPushButton#layerRow {
  background: #10151c; border: 1px solid #202833; border-radius: 6px; text-align: left; padding: 5px 8px;
  font-size: 12px; color: #d5dce3;
}
QPushButton#layerRow:hover { border-color: #3c4a5b; background: #161d27; }
QPushButton#layerRow:checked { background: #1d2633; border-color: #cca24e; color: #f4f6f8; font-weight: 700; }
QPushButton#choice {
  background: #11161e; border: 1px solid #28323f; border-radius: 7px; text-align: left; padding: 6px 9px;
}
QPushButton#choice:hover { border-color: #cca24e; background: #171e29; }
QLabel#title { font-size: 17px; font-weight: 800; letter-spacing: 0.6px; color: #f2f5f8; }
QLabel#section { font-size: 13px; font-weight: 700; color: #cfd7e0; }
QLabel#muted { color: #8c99a8; font-size: 12px; }
QLabel#metric { font-size: 42px; font-weight: 800; color: #ecc26a; }
QLabel#metricValue { font-size: 19px; font-weight: 800; color: #f0f4f8; }
QLabel#metricLabel { color: #8e9ba9; font-size: 11px; }
QLabel#badge {
  background: #1a212b; border: 1px solid #293340; border-radius: 5px; padding: 3px 7px;
  color: #aab6c4; font-size: 11px;
}
QTabWidget::pane { border: none; border-top: 1px solid #202833; margin-top: -1px; }
QTabBar::tab {
  padding: 7px 14px; background: transparent; color: #8d9aa8; border: none;
  border-bottom: 2px solid transparent; font-weight: 600;
}
QTabBar::tab:hover { color: #dfe5ec; }
QTabBar::tab:selected { color: #ecc26a; border-bottom: 2px solid #ecc26a; }
QProgressBar { border: 1px solid #2b3542; border-radius: 4px; text-align: center; height: 14px; background: #0b0f14; }
QProgressBar::chunk { background: #cca24e; border-radius: 3px; }
QSlider::groove:horizontal { height: 4px; background: #26303d; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #cca24e; border-radius: 2px; }
QSlider::handle:horizontal {
  background: #ecc26a; border: 1px solid #0e1217; width: 13px; height: 13px; margin: -5px 0; border-radius: 7px;
}
QScrollBar:vertical { background: transparent; width: 7px; margin: 2px; }
QScrollBar::handle:vertical { background: #2b3644; border-radius: 3px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #435367; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar:horizontal { background: transparent; height: 7px; margin: 2px; }
QScrollBar::handle:horizontal { background: #2b3644; border-radius: 3px; min-width: 28px; }
QScrollBar::handle:horizontal:hover { background: #435367; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QCheckBox { spacing: 6px; }
"""


class NumericTableWidgetItem(QTableWidgetItem):
    """Table cell that sorts numerically via UserRole while displaying formatted text."""

    def __init__(self, text: str, sort_value: float) -> None:
        super().__init__(text)
        self.setData(Qt.ItemDataRole.UserRole, float(sort_value))
        self.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __lt__(self, other: QTableWidgetItem) -> bool:
        left = self.data(Qt.ItemDataRole.UserRole)
        right = other.data(Qt.ItemDataRole.UserRole)
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            return left < right
        return super().__lt__(other)


def _material_badge_icon(material: ArmorMaterial) -> QIcon:
    """Return a real material reference image or colored swatch icon (never a '?' placeholder)."""
    asset_map = {
        ArmorMaterial.CERAMIC: "ceramic.png",
        ArmorMaterial.STEEL: "steel.png",
        ArmorMaterial.UHMWPE: "uhmwpe.png",
        ArmorMaterial.ARAMID: "aramid.png",
        ArmorMaterial.TITANIUM: "titanium.png",
        ArmorMaterial.COMBINED: "combined.webp",
    }
    filename = asset_map.get(material)
    if filename:
        path = resource_path("items", "armor", filename)
        if path.exists():
            return QIcon(str(path))
    swatch_colors = {
        ArmorMaterial.ALUMINUM: "#8ca3b8",
        ArmorMaterial.GLASS: "#7ec8d9",
    }
    pixmap = QPixmap(16, 16)
    pixmap.fill(QColor(swatch_colors.get(material, "#9aa5b1")))
    return QIcon(pixmap)


class SyncSignals(QObject):
    result = Signal(object)


class SyncWorker(QRunnable):
    def __init__(self, store: SnapshotStore, force: bool) -> None:
        super().__init__()
        self.store = store
        self.force = force
        self.signals = SyncSignals()

    @Slot()
    def run(self) -> None:
        result = run_sync(self.store, force=self.force)
        try:
            self.signals.result.emit(result)
        except RuntimeError:
            # The window may have closed while the network request was finishing.
            return


class MainWindow(QMainWindow):
    """Two-region progressive UI: compact query rail plus a result workspace."""

    def __init__(self, database: Database) -> None:
        super().__init__()
        # Some offscreen Windows environments cannot enumerate installed fonts.
        # Direct embedders must load the same real font as the application entry.
        font_path = Path("C:/Windows/Fonts/msyh.ttc")
        if font_path.exists() and "Microsoft YaHei UI" not in QFontDatabase.families():
            QFontDatabase.addApplicationFont(str(font_path))
        self.setFont(QFont("Microsoft YaHei UI", 10))
        self.database = database
        self._restoring_session = True
        settings_directory = os.getenv("EFT_TEST_SETTINGS_DIRECTORY")
        self.settings = (QSettings(str(Path(settings_directory)/"EFTCalculator.ini"), QSettings.Format.IniFormat)
                         if settings_directory else QSettings("EFTCalculator", "EFTCalculator"))
        requested_locale = os.getenv("EFT_CALCULATOR_LANG") or str(
            self.settings.value("language", "system")
        )
        self.i18n = I18n(requested_locale)
        self.ruleset = CurrentApproximation()
        self.ammo_items: list[Ammo] = []
        self._favorites_only = False
        self.selected_ammo: Ammo | None = None
        self.layers: list[ArmorLayer] = []
        self.current_result = None
        self.current_scenario: ShotScenario | None = None
        self.worker: SimulationWorker | None = None
        self.sync_worker: SyncWorker | None = None
        self.thread_pool = QThreadPool.globalInstance()
        self._updating_durability = False
        self._lab_mode = False
        self._generation = 0
        self._running_workers = {}
        self._editing_layer = None
        self._ammo_icon_network = QNetworkAccessManager(self)
        self._ammo_icon_requests: set[str] = set()
        self._ammo_icon_failures: set[str] = set()
        self._ammo_icon_refresh_timer = QTimer(self)
        self._ammo_icon_refresh_timer.setSingleShot(True)
        self._ammo_icon_refresh_timer.setInterval(120)
        self._ammo_icon_refresh_timer.timeout.connect(self._refresh_icon_views)
        self._analysis_timer = QTimer(self)
        self._analysis_timer.setSingleShot(True)
        self._analysis_timer.setInterval(120)
        self._analysis_timer.timeout.connect(self._analyze)
        self.setWindowTitle(self._t("EFT Calculator · 分层护甲与弹药模拟"))
        self.setWindowIcon(QIcon(str(resource_path("icons", "app-icon.png"))))
        self.resize(1440, 900)
        self.setMinimumSize(360, 480)
        self._build_ui()
        self._apply_i18n()
        self._build_shortcuts()
        self._restore_settings()
        self._refresh_ammo()
        self._reset_all()
        self._restore_session()
        self._restoring_session = False
        self._schedule_analysis()
        if database.recovery_backup:
            self.status.setText(self._t("损坏数据库已完整保存在 {path}，当前使用离线目录。", path=database.recovery_backup))
        self._startup_sync_timer = QTimer(self)
        self._startup_sync_timer.setSingleShot(True)
        self._startup_sync_timer.setInterval(900)
        self._startup_sync_timer.timeout.connect(self._load_cached_snapshot)
        self._startup_sync_timer.start()

    def _t(self, source: str, **values: object) -> str:
        return self.i18n.translate(source, **values)

    def _material_text(self, value: str) -> str:
        names = {"ceramic":"陶瓷", "steel":"钢", "aramid":"芳纶", "uhmwpe":"超高分子量聚乙烯",
                 "titanium":"钛", "aluminum":"铝", "glass":"玻璃", "combined":"复合"}
        return self._t(names.get(value, "未知材料"))

    def _translate_widget_tree(self, root: QWidget) -> None:
        widgets = [root, *root.findChildren(QWidget)]
        for widget in widgets:
            if widget.windowTitle():
                widget.setWindowTitle(self._t(widget.windowTitle()))
            if isinstance(widget, QAbstractButton) and widget.text() and not widget.property("keep_label"):
                widget.setText(self._t(widget.text()))
            if isinstance(widget, QLabel) and widget.text():
                widget.setText(self._t(widget.text()))
            if isinstance(widget, QLineEdit) and widget.placeholderText():
                widget.setPlaceholderText(self._t(widget.placeholderText()))
            if isinstance(widget, QComboBox):
                for index in range(widget.count()):
                    widget.setItemText(index, self._t(widget.itemText(index)))
            if isinstance(widget, QTabWidget):
                for index in range(widget.count()):
                    widget.setTabText(index, self._t(widget.tabText(index)))
            if isinstance(widget, QTableWidget):
                for column in range(widget.columnCount()):
                    header = widget.horizontalHeaderItem(column)
                    if header:
                        header.setText(self._t(header.text()))

    def _apply_i18n(self) -> None:
        self._translate_widget_tree(self)
        charts = (
            (self.plot, "每发至少一颗弹丸穿透全部选定层", "穿透概率", "发次（扳机次数）", "%"),
            (self.durability_plot, "射击后各层平均剩余耐久", "耐久点数", "发次；0 = 射击前", None),
            (self.durability_sweep, "当前选中层：首颗弹丸穿透全部层的概率", "概率", "选中层当前耐久（其他层不变）", "%"),
        )
        for plot, title, left, bottom, units in charts:
            plot.setTitle(self._t(title))
            plot.setLabel("left", self._t(left), units=units)
            plot.setLabel("bottom", self._t(bottom))

    def _change_language(self, locale: str) -> None:
        self.i18n.set_locale(locale)
        self.settings.setValue("language", self.i18n.locale)
        self._apply_i18n()
        self._refresh_ammo()
        self._refresh_armor_preset_labels()
        self._refresh_layers()
        if self.selected_ammo:
            self._render_selected_ammo()
        if self.current_result is not None:
            self._show_result(self.current_result)

    def _build_ui(self) -> None:
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(12, 8, 12, 6)
        outer.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        brand = QLabel("EFT CALCULATOR")
        brand.setObjectName("title")
        self.brand_label = brand
        top.addWidget(brand)
        self.global_search = QLineEdit()
        self.global_search.setPlaceholderText("搜索弹药、简称、别名或口径  ·  Ctrl+K")
        self.global_search.setClearButtonEnabled(True)
        self.global_search.setMaximumWidth(520)
        self.global_search.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.global_search.textChanged.connect(self._refresh_ammo)
        self.global_search.returnPressed.connect(self._open_ammo_search)
        top.addWidget(self.global_search, 1)
        top.addStretch(0)
        self.mode_button = QPushButton("快速")
        self.mode_button.setObjectName("ghost")
        self.mode_button.setCheckable(True)
        self.mode_button.clicked.connect(self._toggle_lab)
        top.addWidget(self.mode_button)
        self.favorites_button = QPushButton("★ 收藏")
        self.favorites_button.setObjectName("ghost")
        self.favorites_button.clicked.connect(lambda: self._open_ammo_search(favorites=True))
        top.addWidget(self.favorites_button)
        self.sync_button = QPushButton("数据 · 内置")
        self.sync_button.setObjectName("ghost")
        self.sync_button.clicked.connect(self._sync_now)
        top.addWidget(self.sync_button)
        self.lang_toggle_button = QPushButton("ZH / EN")
        self.lang_toggle_button.setObjectName("ghost")
        self.lang_toggle_button.clicked.connect(self._toggle_language)
        top.addWidget(self.lang_toggle_button)
        settings_button = QPushButton("设置")
        settings_button.setObjectName("ghost")
        settings_button.clicked.connect(self._show_data_settings)
        top.addWidget(settings_button)
        outer.addLayout(top)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(6)
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.input_panel = self._build_input_rail()
        left_scroll.setWidget(self.input_panel)
        left_scroll.setMinimumWidth(0)
        left_scroll.setMaximumWidth(16777215)
        self.left_scroll = left_scroll
        self.results_panel = self._build_results_workspace()
        self.splitter.addWidget(left_scroll)
        self.results_scroll = QScrollArea()
        self.results_scroll.setWidgetResizable(True)
        self.results_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.results_scroll.setWidget(self.results_panel)
        self.splitter.addWidget(self.results_scroll)
        self.splitter.setSizes([380, 1060])
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        outer.addWidget(self.splitter, 1)

        footer = QHBoxLayout()
        footer.setSpacing(12)
        self.status = QLabel("就绪 · 计算结果为社区近似")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        latest_audit = BUNDLED_CATALOG.get("audit", {}).get("latest_refresh", {})
        game_ver = latest_audit.get("game_version", "")
        version_text = f"PvP {game_ver} · {DATA_VERSION}" if game_ver else DATA_VERSION
        self.data_version_label = QLabel(version_text)
        self.data_version_label.setObjectName("muted")
        self.data_version_label.setWordWrap(False)
        footer.addWidget(self.data_version_label)
        outer.addLayout(footer)
        self.setCentralWidget(root)
        self.setStyleSheet(STYLE)
        self.search_dialog = self._build_search_dialog()
        self.armor_dialog = self._build_armor_dialog()
        self.search_dialog.finished.connect(self._search_closed)

    def _toggle_language(self) -> None:
        target = "en_US" if self.i18n.locale.startswith("zh") else "zh_CN"
        self._change_language(target)

    def _card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("railSection")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 9, 10, 9)
        layout.setSpacing(6)
        label = QLabel(title)
        label.setObjectName("section")
        layout.addWidget(label)
        return frame, layout

    def _build_input_rail(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(8)

        ammo_card, ammo_layout = self._card("弹药")
        self.selected_ammo_button = QPushButton("选择弹药  ›")
        self.selected_ammo_button.setObjectName("choice")
        self.selected_ammo_button.setMinimumHeight(56)
        self.selected_ammo_button.clicked.connect(self._open_ammo_search)
        ammo_layout.addWidget(self.selected_ammo_button)
        ammo_actions = QHBoxLayout()
        ammo_actions.setSpacing(6)
        self.favorite_button = QPushButton("☆ 收藏当前")
        self.favorite_button.setObjectName("ghost")
        self.favorite_button.clicked.connect(self._toggle_favorite)
        reset_ammo = QPushButton("重置弹药")
        reset_ammo.setObjectName("ghost")
        reset_ammo.clicked.connect(self._reset_ammo)
        ammo_actions.addWidget(self.favorite_button, 1)
        ammo_actions.addWidget(reset_ammo)
        ammo_layout.addLayout(ammo_actions)
        layout.addWidget(ammo_card)

        armor_card, armor_layout = self._card("护甲命中路径")
        preset_row = self.preset_grid = QGridLayout()
        preset_row.setSpacing(5)
        self.preset_buttons = []
        short_presets = ("5级陶 + 3级软", "6级钢", "3级软")
        full_presets = list(default_armor_presets())[:3]
        for index, label_text in enumerate(short_presets):
            button = QPushButton(self._t(label_text))
            button.setObjectName("chip")
            button.setToolTip(self._t(full_presets[index]))
            button.setMinimumHeight(30)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _checked=False, value=index: self._choose_preset(value))
            self.preset_buttons.append(button)
            preset_row.addWidget(button, 0, index)
        armor_layout.addLayout(preset_row)
        self.inline_layer_host = QWidget()
        self.inline_layer_layout = QVBoxLayout(self.inline_layer_host)
        self.inline_layer_layout.setContentsMargins(0, 2, 0, 2)
        self.inline_layer_layout.setSpacing(4)
        self.inline_layer_group = QButtonGroup(self)
        self.inline_layer_group.setExclusive(True)
        armor_layout.addWidget(self.inline_layer_host)
        self.path_summary = QLabel("尚未添加护甲")
        self.path_summary.setWordWrap(True)
        self.path_summary.setObjectName("muted")
        armor_layout.addWidget(self.path_summary)
        path_actions = QHBoxLayout()
        path_actions.setSpacing(6)
        edit_path = QPushButton("编辑路径…")
        edit_path.setObjectName("primary")
        edit_path.clicked.connect(self._open_armor_editor)
        reset_armor = QPushButton("重置护甲")
        reset_armor.setObjectName("ghost")
        reset_armor.clicked.connect(self._reset_armor)
        path_actions.addWidget(edit_path, 1)
        path_actions.addWidget(reset_armor)
        armor_layout.addLayout(path_actions)
        layout.addWidget(armor_card)

        durability_card, durability_layout = self._card("当前层耐久")
        self.durability_label = QLabel("请先添加护甲")
        self.durability_label.setObjectName("muted")
        self.durability_label.setWordWrap(True)
        durability_layout.addWidget(self.durability_label)
        durability_row = QHBoxLayout()
        durability_row.setSpacing(6)
        self.durability_slider = QSlider(Qt.Orientation.Horizontal)
        self.durability_slider.setRange(0, 1000)
        self.durability_slider.valueChanged.connect(self._durability_changed)
        self.durability_spin = QDoubleSpinBox()
        self.durability_spin.setDecimals(1)
        self.durability_spin.setSingleStep(1)
        self.durability_spin.setFixedWidth(92)
        self.durability_spin.valueChanged.connect(self._durability_spin_changed)
        durability_row.addWidget(self.durability_slider, 1)
        durability_row.addWidget(self.durability_spin)
        durability_layout.addLayout(durability_row)
        quick_row = QHBoxLayout()
        quick_row.setSpacing(4)
        for title, ratio in (("修满", 1.0), ("75", 0.75), ("50", 0.5), ("25", 0.25), ("损坏", 0.0)):
            button = QPushButton(title)
            button.setObjectName("chip")
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setMinimumHeight(28)
            button.clicked.connect(
                lambda _checked=False, current=ratio: self._set_durability_ratio(current)
            )
            quick_row.addWidget(button)
        durability_layout.addLayout(quick_row)
        layout.addWidget(durability_card)

        scenario_card, scenario_layout = self._card("射击条件")
        conditions = QFormLayout()
        conditions.setSpacing(6)
        conditions.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.body_part = QComboBox()
        self.body_part.addItem("胸部（85 HP）", BodyPart.THORAX)
        self.body_part.addItem("头部（35 HP）", BodyPart.HEAD)
        self.body_part.addItem("腹部（不预测致死）", BodyPart.STOMACH)
        self.body_part.currentIndexChanged.connect(self._schedule_analysis)
        self.shots = QSpinBox()
        self.shots.setRange(1, 100)
        self.shots.setValue(3)
        self.shots.valueChanged.connect(self._schedule_analysis)
        conditions.addRow("命中部位", self.body_part)
        conditions.addRow("连续射击", self.shots)
        scenario_layout.addLayout(conditions)

        self.advanced_button = QPushButton("距离与高级参数  ›")
        self.advanced_button.setObjectName("link")
        self.advanced_button.setCheckable(True)
        self.advanced_button.clicked.connect(self._toggle_advanced)
        scenario_layout.addWidget(self.advanced_button)
        self.advanced_panel = QWidget()
        advanced_form = QFormLayout(self.advanced_panel)
        advanced_form.setContentsMargins(0, 4, 0, 0)
        advanced_form.setSpacing(6)
        self.distance = QSpinBox()
        self.distance.setRange(0, 1000)
        self.distance.setSuffix(" m")
        self.distance.valueChanged.connect(self._schedule_analysis)
        self.distance_decay = QCheckBox("实验性距离衰减（未实测）")
        self.distance_decay.toggled.connect(self._schedule_analysis)
        self.iterations = QComboBox()
        self.iterations.addItem("1,000（快速）", 1000)
        self.iterations.addItem("10,000（标准）", 10000)
        self.iterations.addItem("100,000（高精度）", 100000)
        self.ruleset_combo = QComboBox()
        self.ruleset_combo.addItem("当前社区近似", "current")
        self.ruleset_combo.addItem("实验性距离强化", "experimental")
        self.ruleset_combo.currentIndexChanged.connect(self._ruleset_changed)
        advanced_form.addRow("距离", self.distance)
        advanced_form.addRow(self.distance_decay)
        advanced_form.addRow("蒙特卡洛", self.iterations)
        advanced_form.addRow("规则集", self.ruleset_combo)
        self.simulate_button = QPushButton("运行蒙特卡洛")
        self.simulate_button.setObjectName("primary")
        self.simulate_button.clicked.connect(self._run_simulation)
        advanced_form.addRow(self.simulate_button)
        self.progress = QProgressBar()
        self.progress.hide()
        advanced_form.addRow(self.progress)
        self.advanced_panel.hide()
        scenario_layout.addWidget(self.advanced_panel)
        layout.addWidget(scenario_card)

        reset_all = QPushButton("重置所有")
        reset_all.setObjectName("ghost")
        reset_all.clicked.connect(self._reset_all)
        layout.addWidget(reset_all)
        layout.addStretch()
        return panel

    def _build_results_workspace(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(6, 0, 2, 0)
        layout.setSpacing(8)

        hero = QFrame()
        hero.setObjectName("hero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(14, 10, 14, 10)
        hero_layout.setSpacing(14)

        hero_left = QVBoxLayout()
        hero_left.setSpacing(2)
        hero_label = QLabel("首发穿过全部护甲并到达人体")
        hero_label.setObjectName("metricLabel")
        self.penetration_metric = QLabel("—")
        self.penetration_metric.setObjectName("metric")
        self.conclusion = QLabel("选择弹药和护甲后自动计算")
        self.conclusion.setWordWrap(True)
        hero_left.addWidget(hero_label)
        hero_left.addWidget(self.penetration_metric)
        hero_left.addWidget(self.conclusion)
        hero_layout.addLayout(hero_left, 1)

        hero_right = QVBoxLayout()
        hero_right.setSpacing(6)
        hero_right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.result_context = QLabel("快速模式\n社区近似")
        self.result_context.setObjectName("badge")
        self.result_context.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.result_context.setWordWrap(False)
        hero_right.addWidget(self.result_context, 0, Qt.AlignmentFlag.AlignRight)
        exports = QHBoxLayout()
        exports.setSpacing(6)
        export_csv_button = QPushButton("导出 CSV")
        export_csv_button.setObjectName("ghost")
        export_csv_button.clicked.connect(lambda: self._export("csv"))
        export_json_button = QPushButton("导出 JSON")
        export_json_button.setObjectName("ghost")
        export_json_button.clicked.connect(lambda: self._export("json"))
        exports.addWidget(export_csv_button)
        exports.addWidget(export_json_button)
        hero_right.addLayout(exports)
        hero_layout.addLayout(hero_right)
        layout.addWidget(hero)

        metrics = QGridLayout()
        metrics.setSpacing(6)
        self.metric_grid = metrics
        self.metric_cards = []
        self.result_values: dict[str, QLabel] = {}
        self.result_labels: dict[str, QLabel] = {}
        for index, (key, title) in enumerate(
            (
                ("three", "3 发内至少穿透一次"),
                ("first", "本轮穿透者的平均首穿发次"),
                ("health", "首发期望肉伤"),
                ("blunt", "首发期望钝伤"),
                ("kill", "连续射击致死概率"),
                ("confidence", "规则可信度"),
            )
        ):
            card = QFrame()
            card.setObjectName("metricCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 7, 10, 7)
            card_layout.setSpacing(2)
            label = QLabel(title)
            label.setObjectName("metricLabel")
            label.setWordWrap(True)
            value = QLabel("—")
            value.setObjectName("metricValue")
            value.setWordWrap(True)
            card_layout.addWidget(label)
            card_layout.addWidget(value)
            self.metric_cards.append(card)
            metrics.addWidget(card, index // 3, index % 3)
            self.result_values[key] = value
            self.result_labels[key] = label
        layout.addLayout(metrics)

        audit_bar = QHBoxLayout()
        audit_bar.setSpacing(8)
        self.audit_summary_label = QLabel()
        self.audit_summary_label.setObjectName("muted")
        self.audit_summary_label.setWordWrap(True)
        audit_bar.addWidget(self.audit_summary_label, 1)
        self.audit_toggle = QPushButton("展开说明  ›")
        self.audit_toggle.setObjectName("link")
        self.audit_toggle.setCheckable(True)
        self.audit_toggle.clicked.connect(self._toggle_audit_details)
        audit_bar.addWidget(self.audit_toggle)
        layout.addLayout(audit_bar)

        self.audit_context = QLabel()
        self.audit_context.setWordWrap(True)
        self.audit_context.setObjectName("muted")
        self.audit_context.setContentsMargins(6, 0, 6, 4)
        self.audit_context.hide()
        layout.addWidget(self.audit_context)

        self.result_tabs = QTabWidget()
        self.result_tabs.addTab(self._build_layer_tab(), "分层")
        self.result_tabs.addTab(self._build_burst_tab(), "连续射击")
        self.result_tabs.addTab(self._build_chart_tab(), "图表")
        self.result_tabs.addTab(self._build_compare_tab(), "比较")
        self.result_tabs.currentChanged.connect(self._tab_changed)

        self.empty_result_panel = QFrame()
        self.empty_result_panel.setObjectName("card")
        empty_layout = QVBoxLayout(self.empty_result_panel)
        empty_layout.setContentsMargins(14, 12, 14, 12)
        empty_layout.setSpacing(8)
        empty_title = QLabel("常用护甲测试")
        empty_title.setObjectName("section")
        empty_hint = QLabel("一键载入常见组合，立即查看当前弹药的效果。")
        empty_hint.setObjectName("muted")
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_hint)
        common_grid = self.common_grid = QGridLayout()
        common_grid.setSpacing(8)
        self.common_buttons = []
        preset_icons = (
            "ceramic.png",
            "steel.png",
            "aramid.png",
            "steel.png",
            "uhmwpe.png",
            "steel.png",
        )
        for index, (name, layers) in enumerate(default_armor_presets().items()):
            button = QPushButton(f"{self._t(name)}\n{self._t('载入并计算')}")
            button.setObjectName("choice")
            button.setMinimumHeight(64)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            icon_file = resource_path("items", "armor", preset_icons[index % len(preset_icons)])
            if not icon_file.exists():
                icon_file = resource_path("items", "armor", "armor-placeholder.svg")
            button.setIcon(QIcon(str(icon_file)))
            button.setIconSize(QSize(36, 36))
            button.clicked.connect(
                lambda _checked=False, value=index: self._choose_preset(value)
            )
            self.common_buttons.append(button)
            common_grid.addWidget(button, index // 3, index % 3)
        empty_layout.addLayout(common_grid)
        custom_path = QPushButton("自定义护甲路径…")
        custom_path.setObjectName("primary")
        custom_path.clicked.connect(self._open_armor_editor)
        empty_layout.addWidget(custom_path)
        empty_layout.addStretch()
        layout.addWidget(self.empty_result_panel, 1)
        layout.addWidget(self.result_tabs, 1)
        return panel

    def _toggle_audit_details(self, checked: bool) -> None:
        self.audit_context.setVisible(checked)
        self.audit_toggle.setText(self._t("收起说明  ⌄" if checked else "展开说明  ›"))

    def _configure_table(self, table: QTableWidget, stretch_col: int = 0) -> None:
        table.verticalHeader().hide()
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setShowGrid(False)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.verticalHeader().setDefaultSectionSize(32)
        header = table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for col in range(table.columnCount()):
            mode = (
                QHeaderView.ResizeMode.Stretch
                if col == stretch_col
                else QHeaderView.ResizeMode.ResizeToContents
            )
            header.setSectionResizeMode(col, mode)

    def _build_layer_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(6)
        hint = QLabel("本表描述首发的第一颗弹丸；剩余伤害/穿深以该层被穿透为条件，不是整发霰弹总伤害。")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.layer_result_table = QTableWidget(0, 7)
        self.layer_result_table.setHorizontalHeaderLabels(
            ["层", "条件穿透", "累计穿透", "停止", "耐久损失", "剩余伤害", "剩余穿深"]
        )
        self._configure_table(self.layer_result_table, stretch_col=0)
        layout.addWidget(self.layer_result_table, 1)
        return page

    def _build_burst_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        self.burst_table = QTableWidget(0, 4)
        self.burst_table.setHorizontalHeaderLabels(["发次", "本发穿透", "累计致死", "各层平均耐久"])
        self._configure_table(self.burst_table, stretch_col=3)
        layout.addWidget(self.burst_table, 1)
        return page

    def _build_chart_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(6)
        pg.setConfigOption("background", "#0e1217")
        pg.setConfigOption("foreground", "#9aa7b5")
        self.plot = pg.PlotWidget(title="每发至少一颗弹丸穿透全部选定层")
        self.plot.setLabel("left", "穿透概率", units="%")
        self.plot.setLabel("bottom", "发次（扳机次数）")
        self.plot.setYRange(0, 100)
        self.durability_plot = pg.PlotWidget(title="射击后各层平均剩余耐久")
        self.durability_plot.setLabel("left", "耐久点数")
        self.durability_plot.setLabel("bottom", "发次；0 = 射击前")
        self.durability_plot.addLegend()
        self.durability_sweep = pg.PlotWidget(title="当前选中层：首颗弹丸穿透全部层的概率")
        self.durability_sweep.setLabel("left", "概率", units="%")
        self.durability_sweep.setLabel("bottom", "选中层当前耐久（其他层不变）")
        for plot in (self.plot, self.durability_plot, self.durability_sweep):
            plot.showGrid(x=True, y=True, alpha=0.22)
            plot.setMinimumHeight(150)
            layout.addWidget(plot)
        return page

    def _build_compare_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(6)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.compare_search = QLineEdit()
        self.compare_search.setPlaceholderText("过滤弹药名称或口径…")
        self.compare_search.setClearButtonEnabled(True)
        self.compare_search.textChanged.connect(self._refresh_compare)
        toolbar.addWidget(self.compare_search, 1)
        self.compare_caliber = QComboBox()
        self.compare_caliber.addItem("全部口径", "")
        self.compare_caliber.addItem("仅当前口径", "__current__")
        preferred = ("5.56x45", "5.45x39", "7.62x39", "7.62x51", "7.62x54R", "9x19", ".300 BLK", "4.6x30", "5.7x28", "5.8x42", ".45 ACP", "12/70")
        calibers = {display_caliber(ammo.caliber) for ammo in self.database.all_ammo()}
        for caliber in [v for v in preferred if v in calibers] + sorted(calibers - set(preferred)):
            self.compare_caliber.addItem(caliber, caliber)
        self.compare_caliber.currentIndexChanged.connect(self._refresh_compare)
        toolbar.addWidget(self.compare_caliber)
        self.compare_favorites_only = QCheckBox("仅看收藏")
        self.compare_favorites_only.toggled.connect(self._refresh_compare)
        toolbar.addWidget(self.compare_favorites_only)
        layout.addLayout(toolbar)

        hint = QLabel("单颗弹丸、相同距离/护甲的解析比较；非整发霰弹概率。双击可选中弹药。")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.compare_table = QTableWidget(0, 6)
        self.compare_table.setHorizontalHeaderLabels(
            ["弹药", "口径", "首颗穿透", "每发弹丸数", "穿深", "首颗期望肉伤"]
        )
        self._configure_table(self.compare_table, stretch_col=0)
        self.compare_table.setSortingEnabled(True)
        self.compare_table.sortItems(2, Qt.SortOrder.DescendingOrder)
        self.compare_table.cellDoubleClicked.connect(self._use_compare_ammo)
        layout.addWidget(self.compare_table, 1)
        return page

    def _build_search_dialog(self) -> QDialog:
        dialog = QDialog(self)
        dialog.setWindowTitle("选择弹药")
        dialog.resize(1020, 720)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("名称 / 简称 / 别名 / 口径")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._search_dialog_changed)
        top_bar.addWidget(self.search_input, 1)

        self.ammo_sort_combo = QComboBox()
        self.ammo_sort_combo.addItem("按相关度", "relevance")
        self.ammo_sort_combo.addItem("按穿深降序", "pen")
        self.ammo_sort_combo.addItem("按伤害降序", "damage")
        self.ammo_sort_combo.currentIndexChanged.connect(self._refresh_ammo)
        top_bar.addWidget(self.ammo_sort_combo)

        self.search_fav_toggle = QPushButton("★ 收藏")
        self.search_fav_toggle.setObjectName("chip")
        self.search_fav_toggle.setCheckable(True)
        self.search_fav_toggle.toggled.connect(self._toggle_search_favorites)
        top_bar.addWidget(self.search_fav_toggle)

        self.ammo_count_label = QLabel()
        self.ammo_count_label.setObjectName("badge")
        top_bar.addWidget(self.ammo_count_label)
        layout.addLayout(top_bar)

        self.completion_model = QStringListModel(self)
        self.completion_lookup: dict[str, str] = {}
        self.ammo_completer = QCompleter(self.completion_model, self)
        self.ammo_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.ammo_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.ammo_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.ammo_completer.activated.connect(self._use_ammo_completion)
        self.global_search.setCompleter(self.ammo_completer)

        self.caliber_filter = QComboBox()
        self.caliber_filter.addItem("全部口径", "")
        preferred = (
            "5.56x45",
            "5.45x39",
            "7.62x39",
            "7.62x51",
            "7.62x54R",
            "9x19",
            ".300 BLK",
            "4.6x30",
            "5.7x28",
            "5.8x42",
            ".45 ACP",
            "12/70",
        )
        calibers = {display_caliber(ammo.caliber) for ammo in self.database.all_ammo()}
        ordered = [value for value in preferred if value in calibers] + sorted(
            calibers - set(preferred)
        )
        for caliber in ordered:
            self.caliber_filter.addItem(caliber, caliber)
        self.caliber_filter.currentIndexChanged.connect(self._refresh_ammo)
        self.caliber_filter.hide()

        self.caliber_group = QButtonGroup(self)
        self.caliber_group.setExclusive(True)
        primary_row = QHBoxLayout()
        primary_row.setSpacing(5)
        self.more_calibers_panel = QWidget()
        more_grid = QGridLayout(self.more_calibers_panel)
        more_grid.setContentsMargins(0, 4, 0, 2)
        more_grid.setSpacing(5)

        primary_limit = 9  # "全部口径" + 8 most popular calibers stay on one clean row
        for index in range(self.caliber_filter.count()):
            button = QPushButton(self.caliber_filter.itemText(index))
            button.setObjectName("chip")
            button.setCheckable(True)
            button.clicked.connect(
                lambda _checked=False, value=index: self.caliber_filter.setCurrentIndex(value)
            )
            self.caliber_group.addButton(button, index)
            if index < primary_limit:
                primary_row.addWidget(button)
            else:
                extra_index = index - primary_limit
                more_grid.addWidget(button, extra_index // 7, extra_index % 7)

        self.more_calibers_button = QPushButton("更多口径  ›")
        self.more_calibers_button.setObjectName("link")
        self.more_calibers_button.setCheckable(True)
        self.more_calibers_button.clicked.connect(self._toggle_more_calibers)
        primary_row.addWidget(self.more_calibers_button)
        primary_row.addStretch(1)
        self.caliber_group.button(0).setChecked(True)
        layout.addLayout(primary_row)
        self.more_calibers_panel.hide()
        layout.addWidget(self.more_calibers_panel)

        self.ammo_list = QListWidget()
        self.ammo_list.setIconSize(QSize(34, 34))
        self.ammo_list.setAlternatingRowColors(True)
        self.ammo_list.setMinimumHeight(300)
        self.ammo_list.itemActivated.connect(
            lambda item: self._select_ammo_by_id(item.data(Qt.ItemDataRole.UserRole), close=True)
        )
        self.ammo_list.currentRowChanged.connect(self._select_ammo)
        layout.addWidget(self.ammo_list, 1)

        # Compact single-row quick choices with caliber context (preserves ammo_choice_group contract).
        self.ammo_choice_group = QButtonGroup(self)
        self.ammo_choice_group.setExclusive(True)
        self.ammo_choice_host = QWidget()
        self.ammo_choice_grid = QGridLayout(self.ammo_choice_host)
        self.ammo_choice_grid.setContentsMargins(0, 0, 0, 0)
        self.ammo_choice_grid.setSpacing(5)
        layout.addWidget(self.ammo_choice_host)

        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(8)
        self.custom_editor_toggle = QPushButton("手动编辑弹药参数  ›")
        self.custom_editor_toggle.setObjectName("link")
        self.custom_editor_toggle.setCheckable(True)
        self.custom_editor_toggle.clicked.connect(self._toggle_custom_ammo_editor)
        bottom_bar.addWidget(self.custom_editor_toggle)
        bottom_bar.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
        buttons.rejected.connect(dialog.reject)
        bottom_bar.addWidget(buttons)
        layout.addLayout(bottom_bar)

        editor = QFrame()
        editor.setObjectName("card")
        self.custom_ammo_editor = editor
        editor_layout = QFormLayout(editor)
        editor_layout.setContentsMargins(10, 8, 10, 8)
        editor_layout.setSpacing(6)
        self.custom_ammo_name = QLineEdit()
        self.custom_ammo_damage = QDoubleSpinBox()
        self.custom_ammo_damage.setRange(0, 1000)
        self.custom_ammo_penetration = QDoubleSpinBox()
        self.custom_ammo_penetration.setRange(0, 200)
        self.custom_ammo_armor_damage = QDoubleSpinBox()
        self.custom_ammo_armor_damage.setRange(0, 100)
        self.custom_ammo_projectiles = QSpinBox()
        self.custom_ammo_projectiles.setRange(1, 64)
        editor_layout.addRow("自定义名称", self.custom_ammo_name)
        editor_layout.addRow("伤害", self.custom_ammo_damage)
        editor_layout.addRow("穿深", self.custom_ammo_penetration)
        editor_layout.addRow("甲伤 %", self.custom_ammo_armor_damage)
        editor_layout.addRow("弹丸数", self.custom_ammo_projectiles)
        use_custom = QPushButton("使用这些弹药数值")
        use_custom.setObjectName("primary")
        use_custom.clicked.connect(self._apply_custom_ammo)
        editor_layout.addRow(use_custom)
        editor.hide()
        layout.addWidget(editor)
        return dialog

    def _toggle_more_calibers(self, checked: bool) -> None:
        self.more_calibers_panel.setVisible(checked)
        self.more_calibers_button.setText(
            self._t("收起口径  ⌄" if checked else "更多口径  ›")
        )

    def _toggle_search_favorites(self, checked: bool) -> None:
        self._favorites_only = checked
        self._refresh_ammo()

    def _toggle_custom_ammo_editor(self, checked: bool) -> None:
        self.custom_ammo_editor.setVisible(checked)
        self.custom_editor_toggle.setText(
            self._t("手动编辑弹药参数  ⌄" if checked else "手动编辑弹药参数  ›")
        )

    def _build_armor_dialog(self) -> QDialog:
        dialog = QDialog(self)
        dialog.setWindowTitle("护甲路径编辑器")
        dialog.resize(1060, 680)
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(8)

        hint = QLabel("按等级/材质筛选插板，或手动输入。载具仅为示例组合，不验证实际兼容性；仅计算你选定的同一命中路径。")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        outer.addWidget(hint)

        body = QHBoxLayout()
        body.setSpacing(12)

        # Left column: Plate picker & layer parameters (scrollable if narrow/short)
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_widget = QWidget()
        left = QVBoxLayout(left_widget)
        left.setContentsMargins(0, 0, 6, 0)
        left.setSpacing(8)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        self.plate_search_input = QLineEdit()
        self.plate_search_input.setPlaceholderText("搜索插板名称…")
        self.plate_search_input.setClearButtonEnabled(True)
        self.plate_search_input.textChanged.connect(self._armor_slot_changed)
        filter_row.addWidget(self.plate_search_input, 1)

        self.plate_class_filter = QComboBox()
        self.plate_class_filter.addItem("全部等级", 0)
        for level in range(1, 7):
            self.plate_class_filter.addItem(self._t("{armor_class} 级", armor_class=level), level)
        self.plate_material_filter = QComboBox()
        self.plate_material_filter.addItem("全部材质", "")
        for value in MATERIAL_DESTRUCTIBILITY:
            self.plate_material_filter.addItem(self._material_text(value), value)
        self.plate_class_filter.currentIndexChanged.connect(self._armor_slot_changed)
        self.plate_material_filter.currentIndexChanged.connect(self._armor_slot_changed)
        filter_row.addWidget(self.plate_class_filter)
        filter_row.addWidget(self.plate_material_filter)
        left.addLayout(filter_row)

        preset_form = QFormLayout()
        preset_form.setSpacing(6)
        self.carrier_combo = QComboBox()
        for carrier in ARMOR_CARRIERS:
            self.carrier_combo.addItem(carrier.display_name(self.i18n.locale), carrier.id)
        self.carrier_combo.currentIndexChanged.connect(self._armor_carrier_changed)
        self.plate_slot_combo = QComboBox()
        self.plate_slot_combo.currentIndexChanged.connect(self._armor_slot_changed)
        self.plate_combo = QComboBox()
        self.plate_combo.setIconSize(QSize(24, 24))
        self.plate_combo.currentIndexChanged.connect(self._armor_plate_changed)
        for combo in (self.carrier_combo, self.plate_slot_combo, self.plate_combo):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(14)
        preset_form.addRow("载具示例", self.carrier_combo)
        preset_form.addRow("插板位置", self.plate_slot_combo)
        preset_form.addRow("具体插板", self.plate_combo)
        left.addLayout(preset_form)

        type_row = QHBoxLayout()
        type_row.setSpacing(5)
        self.armor_type_group = QButtonGroup(self)
        self.armor_type_group.setExclusive(True)
        for index, (title, value) in enumerate(
            (
                ("硬插板", ArmorLayerType.PLATE),
                ("软甲", ArmorLayerType.SOFT),
                ("头盔", ArmorLayerType.HELMET),
            )
        ):
            button = QPushButton(title)
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setProperty("armor_type", value)
            self.armor_type_group.addButton(button, index)
            type_row.addWidget(button)
        self.armor_type_group.button(0).setChecked(True)
        left.addLayout(type_row)

        class_label = QLabel("等级")
        class_label.setObjectName("metricLabel")
        left.addWidget(class_label)
        class_row = QHBoxLayout()
        class_row.setSpacing(5)
        self.armor_class_group = QButtonGroup(self)
        self.armor_class_group.setExclusive(True)
        for armor_class in range(1, 7):
            button = QPushButton(self._t("{armor_class} 级", armor_class=armor_class))
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setProperty("armor_class", armor_class)
            button.clicked.connect(
                lambda _checked=False, value=armor_class: self.manual_armor_class.setValue(value)
            )
            self.armor_class_group.addButton(button, armor_class)
            class_row.addWidget(button)
        self.armor_class_group.button(5).setChecked(True)
        left.addLayout(class_row)

        mat_label = QLabel("材质")
        mat_label.setObjectName("metricLabel")
        left.addWidget(mat_label)
        mat_grid = QGridLayout()
        mat_grid.setSpacing(5)
        self.material_group = QButtonGroup(self)
        self.material_group.setExclusive(True)
        for row, (title, material) in enumerate(
            (
                ("陶瓷", ArmorMaterial.CERAMIC),
                ("钢", ArmorMaterial.STEEL),
                ("UHMWPE", ArmorMaterial.UHMWPE),
                ("芳纶", ArmorMaterial.ARAMID),
                ("钛", ArmorMaterial.TITANIUM),
                ("复合", ArmorMaterial.COMBINED),
                ("铝", ArmorMaterial.ALUMINUM),
                ("玻璃", ArmorMaterial.GLASS),
            ),
            1,
        ):
            button = QPushButton(title)
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setProperty("material", material)
            button.setProperty("keep_label", title == "UHMWPE")
            button.setIcon(_material_badge_icon(material))
            button.setIconSize(QSize(18, 18))
            self.material_group.addButton(button, row)
            mat_grid.addWidget(button, (row - 1) // 4, (row - 1) % 4)
        self.material_group.button(1).setChecked(True)
        left.addLayout(mat_grid)

        primary_form = QFormLayout()
        primary_form.setSpacing(6)
        self.layer_name_input = QLineEdit()
        self.manual_current_durability = QDoubleSpinBox()
        self.manual_current_durability.setRange(0, 1000)
        self.manual_current_durability.setValue(45)
        primary_form.addRow("层名称", self.layer_name_input)
        primary_form.addRow("当前耐久", self.manual_current_durability)
        left.addLayout(primary_form)

        self.armor_extra_toggle = QPushButton("维修与钝伤参数  ›")
        self.armor_extra_toggle.setObjectName("link")
        self.armor_extra_toggle.setCheckable(True)
        self.armor_extra_toggle.clicked.connect(self._toggle_armor_extra)
        left.addWidget(self.armor_extra_toggle)

        self.armor_extra_panel = QWidget()
        extra_form = QFormLayout(self.armor_extra_panel)
        extra_form.setContentsMargins(0, 2, 0, 0)
        extra_form.setSpacing(6)
        self.manual_armor_class = QSpinBox()
        self.manual_armor_class.setRange(1, 6)
        self.manual_armor_class.setValue(5)
        self.manual_max_durability = QDoubleSpinBox()
        self.manual_max_durability.setRange(0.1, 1000)
        self.manual_max_durability.setValue(45)
        self.manual_repaired_durability = QDoubleSpinBox()
        self.manual_repaired_durability.setRange(0.1, 1000)
        self.manual_repaired_durability.setValue(45)
        self.manual_blunt = QDoubleSpinBox()
        self.manual_blunt.setRange(0, 100)
        self.manual_blunt.setValue(10)
        self.manual_blunt.setSuffix(" %")
        self.manual_armor_class.valueChanged.connect(
            lambda value: self.armor_class_group.button(value).setChecked(True)
        )
        self.manual_max_durability.valueChanged.connect(self._limit_editor_durability)
        self.manual_repaired_durability.valueChanged.connect(self._limit_editor_durability)
        extra_form.addRow("手动等级", self.manual_armor_class)
        extra_form.addRow("维修上限", self.manual_repaired_durability)
        extra_form.addRow("出厂耐久（不可用维修值代替）", self.manual_max_durability)
        extra_form.addRow("钝伤透过率（预设仅示例，可按数据改）", self.manual_blunt)
        self.armor_extra_panel.hide()
        left.addWidget(self.armor_extra_panel)

        self.confirm_layer_button = QPushButton("确认并添加为第 1 层")
        self.confirm_layer_button.setObjectName("primary")
        self.confirm_layer_button.setMinimumHeight(36)
        self.confirm_layer_button.clicked.connect(self._confirm_armor_layer)
        left.addWidget(self.confirm_layer_button)
        left.addStretch(1)
        left_scroll.setWidget(left_widget)
        body.addWidget(left_scroll, 5)

        # Right column: Active hit path always visible without scrolling
        right = QVBoxLayout()
        right.setSpacing(8)
        right_title = QLabel("当前命中路径")
        right_title.setObjectName("section")
        right.addWidget(right_title)
        action_row = QHBoxLayout()
        action_row.setSpacing(5)
        move_up = QPushButton("上移")
        move_up.setObjectName("ghost")
        move_up.clicked.connect(lambda: self._move_layer(-1))
        move_down = QPushButton("下移")
        move_down.setObjectName("ghost")
        move_down.clicked.connect(lambda: self._move_layer(1))
        toggle = QPushButton("启用 / 停用")
        toggle.setObjectName("ghost")
        toggle.clicked.connect(self._toggle_layer_enabled)
        remove = QPushButton("删除")
        remove.setObjectName("ghost")
        remove.clicked.connect(self._remove_layer)
        edit_existing = QPushButton("编辑所选")
        edit_existing.setObjectName("ghost")
        edit_existing.clicked.connect(self._edit_layer)
        action_row.addWidget(edit_existing)
        action_row.addWidget(move_up)
        action_row.addWidget(move_down)
        action_row.addWidget(toggle)
        action_row.addWidget(remove)
        right.addLayout(action_row)
        self.layer_table = QTableWidget(0, 6)
        self.layer_table.setHorizontalHeaderLabels(
            ["层", "名称（双击编辑）", "等级", "材质", "当前/维修/出厂", "状态"]
        )
        self._configure_table(self.layer_table, stretch_col=1)
        self.layer_table.horizontalHeader().setMinimumSectionSize(36)
        self.layer_table.currentCellChanged.connect(self._layer_selection_changed)
        self.layer_table.cellDoubleClicked.connect(lambda *_: self._edit_layer())
        right.addWidget(self.layer_table, 1)
        body.addLayout(right, 6)
        outer.addLayout(body, 1)

        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
        close.rejected.connect(dialog.reject)
        outer.addWidget(close)
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(default_armor_presets().keys())
        self.preset_combo.hide()
        self.layer_actions = QWidget()
        self.layer_actions.hide()
        self._armor_carrier_changed()
        return dialog

    def _toggle_armor_extra(self, checked: bool) -> None:
        self.armor_extra_panel.setVisible(checked)
        self.armor_extra_toggle.setText(
            self._t("维修与钝伤参数  ⌄" if checked else "维修与钝伤参数  ›")
        )

    def _build_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._open_ammo_search)
        QShortcut(QKeySequence("Ctrl+D"), self, activated=self._toggle_favorite)
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self._toggle_lab)
        QShortcut(QKeySequence("Ctrl+1"), self, activated=self._open_ammo_search)
        QShortcut(QKeySequence("Ctrl+2"), self, activated=self._open_armor_editor)
        QShortcut(QKeySequence("Ctrl+3"), self, activated=self._focus_results)
        QShortcut(QKeySequence("Escape"), self, activated=self.global_search.clear)

    def _refresh_ammo(self, *_args) -> None:
        query = self.global_search.text().strip()
        if self._favorites_only or (hasattr(self, "search_dialog") and self.search_dialog.isVisible()):
            query = self.search_input.text().strip()
        caliber = self.caliber_filter.currentData() if hasattr(self, "caliber_filter") else ""
        self.ammo_items = self.database.search_ammo(query, caliber, self.i18n.locale)
        if self._favorites_only:
            self.ammo_items = [item for item in self.ammo_items if self.database.is_favorite(item.id)]
        sort_mode = self.ammo_sort_combo.currentData() if hasattr(self, "ammo_sort_combo") else "relevance"
        if sort_mode == "pen":
            self.ammo_items.sort(key=lambda item: (-item.penetration_power, -item.damage, item.short_name.casefold()))
        elif sort_mode == "damage":
            self.ammo_items.sort(key=lambda item: (-item.damage * item.projectile_count, -item.penetration_power, item.short_name.casefold()))
        if not hasattr(self, "ammo_list"):
            return
        if hasattr(self, "ammo_count_label"):
            self.ammo_count_label.setText(self._t("共 {count} 条", count=len(self.ammo_items)))
        current_id = self.selected_ammo.id if self.selected_ammo else None
        self.ammo_list.blockSignals(True)
        self.ammo_list.clear()
        completion_labels: list[str] = []
        self.completion_lookup = {}
        for ammo in self.ammo_items:
            prefix = "★ " if self.database.is_favorite(ammo.id) else ""
            localized = ammo.display_name(self.i18n.locale)
            english = ammo.localized_names.get("en", ammo.name)
            secondary = f" / {english}" if english != localized else ""
            pellets = f" · ×{ammo.projectile_count}" if ammo.projectile_count > 1 else ""
            item = QListWidgetItem(
                f"{prefix}{ammo.short_name} · {localized}{secondary}\n"
                f"{display_caliber(ammo.caliber)}   "
                + self._t(
                    "伤害 {damage:g} · 穿深 {penetration:g}",
                    damage=ammo.damage,
                    penetration=ammo.penetration_power,
                )
                + f" · {self._t('甲伤 %')[:-2].strip()} {ammo.armor_damage_percent:g}%{pellets}"
            )
            item.setData(Qt.ItemDataRole.UserRole, ammo.id)
            item.setIcon(QIcon(str(self._ammo_icon(ammo))))
            self.ammo_list.addItem(item)
            completion = f"{ammo.short_name} · {localized}"
            completion_labels.append(completion)
            self.completion_lookup[completion] = ammo.id
        # Restoring a highlight is not a user selection. It must not cancel a
        # running calculation or overwrite edits to the custom form.
        if current_id:
            for index, ammo in enumerate(self.ammo_items):
                if ammo.id == current_id:
                    self.ammo_list.setCurrentRow(index)
                    break
        self.ammo_list.blockSignals(False)
        self.completion_model.setStringList(completion_labels)
        self._rebuild_quick_ammo_buttons()

    def _rebuild_quick_ammo_buttons(self) -> None:
        while self.ammo_choice_grid.count():
            item = self.ammo_choice_grid.takeAt(0)
            if item.widget():
                self.ammo_choice_group.removeButton(item.widget())
                item.widget().deleteLater()
        # Show top 4 compact quick picks on a single row with caliber context
        for index, ammo in enumerate(self.ammo_items[:4]):
            button = QPushButton(
                f"{ammo.short_name} ({display_caliber(ammo.caliber)})\n"
                + self._t(
                    "伤害 {damage:g} · 穿深 {penetration:g}",
                    damage=ammo.damage,
                    penetration=ammo.penetration_power,
                )
            )
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setIcon(QIcon(str(self._ammo_icon(ammo))))
            button.setIconSize(QSize(26, 26))
            button.clicked.connect(
                lambda _checked=False, item_id=ammo.id: self._select_ammo_by_id(item_id, close=True)
            )
            self.ammo_choice_group.addButton(button)
            self.ammo_choice_grid.addWidget(button, 0, index)

    def _ammo_icon(self, ammo: Ammo) -> Path:
        # Only exact item IDs are allowed; a short name is not a globally unique identity.
        mapping = {"m855a1":"m855a1.png", "m855":"m855.png", "m995":"m995.png",
                   "762bp":"762bp.png", "7n40":"7n40.png", "545bp":"545bp.png",
                   "m80":"m80.png", "ap20":"ap20.png"}
        item_id = ammo.id.removeprefix("custom-")
        live_icon = resource_path("items", "ammo-live", f"{item_id}.webp")
        if live_icon.exists():
            return live_icon
        if item_id in mapping:
            return resource_path("items", "ammo", mapping[item_id])
        cache_icon = default_database_path().parent / "ammo-icons" / f"{item_id}.webp"
        if cache_icon.exists() and not QImage(str(cache_icon)).isNull():
            return cache_icon
        self._request_ammo_icon(ammo, cache_icon)
        return resource_path("items", "ammo", "ammo-placeholder.svg")

    def _request_ammo_icon(self, ammo: Ammo, cache_path: Path) -> None:
        item_id = ammo.id.removeprefix("custom-")
        if (
            os.getenv("QT_QPA_PLATFORM") == "offscreen"
            or len(item_id) != 24
            or any(character not in "0123456789abcdef" for character in item_id.casefold())
            or item_id in self._ammo_icon_requests
            or item_id in self._ammo_icon_failures
        ):
            return
        url = ammo.image_url or f"https://assets.tarkov.dev/{item_id}-icon.webp"
        self._ammo_icon_requests.add(item_id)
        reply = self._ammo_icon_network.get(QNetworkRequest(QUrl(url)))
        reply.finished.connect(
            lambda current=reply, current_id=item_id, target=cache_path: self._ammo_icon_finished(
                current, current_id, target
            )
        )

    def _ammo_icon_finished(self, reply, item_id: str, cache_path: Path) -> None:
        self._ammo_icon_requests.discard(item_id)
        data = bytes(reply.readAll())
        valid = (
            reply.error() == QNetworkReply.NetworkError.NoError
            and bool(data)
            and not QImage.fromData(data).isNull()
        )
        reply.deleteLater()
        if not valid:
            self._ammo_icon_failures.add(item_id)
            return
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(data)
        self._ammo_icon_refresh_timer.start()

    def _refresh_icon_views(self) -> None:
        self._refresh_ammo()
        if self.selected_ammo:
            self._render_selected_ammo()

    def _use_ammo_completion(self, label: str) -> None:
        item_id = self.completion_lookup.get(label)
        if item_id:
            self._select_ammo_by_id(item_id)
            self.global_search.setText(label.split(" · ", 1)[0])
            self._open_ammo_search()

    def _search_dialog_changed(self, text: str) -> None:
        if not self._favorites_only:
            with QSignalBlocker(self.global_search):
                self.global_search.setText(text)
        self._refresh_ammo()

    def _search_closed(self, *_args) -> None:
        self._favorites_only = False
        self._refresh_ammo()

    def _open_ammo_search(self, *_args, favorites: bool = False) -> None:
        self._favorites_only = favorites
        with QSignalBlocker(self.search_fav_toggle):
            self.search_fav_toggle.setChecked(favorites)
        with QSignalBlocker(self.search_input):
            self.search_input.setText("" if favorites else self.global_search.text())
        self._refresh_ammo()
        self._fit_dialog(self.search_dialog, max_w=1040, max_h=740)
        self.search_input.setFocus()
        self.search_dialog.show()
        self.search_dialog.raise_()

    def _select_ammo(self, row: int) -> None:
        if 0 <= row < len(self.ammo_items):
            self._set_selected_ammo(self.ammo_items[row])

    def _select_ammo_by_id(self, item_id: str, *, close: bool = False) -> None:
        item_id = LEGACY_AMMO_IDS.get(item_id, item_id)
        ammo = next((item for item in self.database.all_ammo() if item.id == item_id), None)
        if ammo:
            self._set_selected_ammo(ammo)
        if close:
            self.search_dialog.accept()

    def _set_selected_ammo(self, ammo: Ammo) -> None:
        self.selected_ammo = ammo
        if any(item.id == ammo.id for item in self.database.all_ammo()):
            self.database.mark_recent(ammo.id)
        self._load_ammo_editor(ammo)
        self._render_selected_ammo()
        self._schedule_analysis()

    def _load_ammo_editor(self, ammo: Ammo) -> None:
        if not hasattr(self, "custom_ammo_name"):
            return
        self.custom_ammo_name.setText(ammo.display_name(self.i18n.locale))
        self.custom_ammo_damage.setValue(ammo.damage)
        self.custom_ammo_penetration.setValue(ammo.penetration_power)
        self.custom_ammo_armor_damage.setValue(ammo.armor_damage_percent)
        self.custom_ammo_projectiles.setValue(ammo.projectile_count)

    def _apply_custom_ammo(self) -> None:
        base = self.selected_ammo or self.database.all_ammo()[0]
        custom_name = self.custom_ammo_name.text().strip() or base.display_name(self.i18n.locale)
        custom = replace(
            base,
            id=f"custom-{base.id}",
            name=custom_name,
            short_name=custom_name,
            damage=self.custom_ammo_damage.value(),
            penetration_power=self.custom_ammo_penetration.value(),
            armor_damage_percent=self.custom_ammo_armor_damage.value(),
            projectile_count=self.custom_ammo_projectiles.value(),
            source_version="manual-override",
            aliases=(),
            localized_names={"en": custom_name, "zh": custom_name},
        )
        self._set_selected_ammo(custom)

    def _render_selected_ammo(self) -> None:
        ammo = self.selected_ammo
        if ammo is None:
            return
        self.selected_ammo_button.setText(
            f"{ammo.short_name[:25]} \u00b7 {display_caliber(ammo.caliber)}\n"
            + self._t("伤害 {damage:g}  穿深 {penetration:g}\n甲伤 {armor:g}%  弹丸 {pellets} (全命中)",
                      damage=ammo.damage, penetration=ammo.penetration_power,
                      armor=ammo.armor_damage_percent, pellets=ammo.projectile_count)
        )
        self.selected_ammo_button.setToolTip(ammo.display_name(self.i18n.locale))
        self.selected_ammo_button.setIcon(QIcon(str(self._ammo_icon(ammo))))
        self.selected_ammo_button.setIconSize(QSize(40, 40))
        self.favorite_button.setText(
            self._t("\u2605 \u5df2\u6536\u85cf") if self.database.is_favorite(ammo.id) else self._t("\u2606 \u6536\u85cf\u5f53\u524d")
        )

    def _toggle_favorite(self) -> None:
        if not self.selected_ammo:
            return
        favorite = not self.database.is_favorite(self.selected_ammo.id)
        self.database.set_favorite(self.selected_ammo.id, favorite)
        self.favorite_button.setText(self._t("★ 已收藏") if favorite else self._t("☆ 收藏当前"))

    def _choose_preset(self, index: int) -> None:
        self.preset_combo.setCurrentIndex(index)
        preset = list(default_armor_presets().values())[index]
        self.layers = [layer.clone() for layer in preset]
        self._refresh_layers()
        self._schedule_analysis()

    def _open_armor_editor(self) -> None:
        self._editing_layer = None
        self._refresh_layers()
        self._fit_dialog(self.armor_dialog, max_w=1080, max_h=700)
        self.armor_dialog.show()
        self.armor_dialog.raise_()

    def _armor_carrier_changed(self, *_args) -> None:
        carrier_id = self.carrier_combo.currentData()
        carrier = next(item for item in ARMOR_CARRIERS if item.id == carrier_id)
        previous_slot = self.plate_slot_combo.currentData()
        self.plate_slot_combo.blockSignals(True)
        self.plate_slot_combo.clear()
        language = "zh" if self.i18n.locale.startswith("zh") else "en"
        for slot in carrier.defaults:
            self.plate_slot_combo.addItem(ARMOR_SLOT_NAMES[slot][language], slot)
        self.plate_slot_combo.blockSignals(False)
        if previous_slot in carrier.defaults:
            self.plate_slot_combo.setCurrentIndex(list(carrier.defaults).index(previous_slot))
        self._armor_slot_changed()

    def _refresh_armor_preset_labels(self) -> None:
        carrier_id = self.carrier_combo.currentData()
        self.carrier_combo.blockSignals(True)
        self.carrier_combo.clear()
        for carrier in ARMOR_CARRIERS:
            self.carrier_combo.addItem(carrier.display_name(self.i18n.locale), carrier.id)
        for index in range(self.carrier_combo.count()):
            if self.carrier_combo.itemData(index) == carrier_id:
                self.carrier_combo.setCurrentIndex(index)
                break
        self.carrier_combo.blockSignals(False)
        self._armor_carrier_changed()

    def _armor_slot_changed(self, *_args) -> None:
        slot = self.plate_slot_combo.currentData()
        if not slot:
            return
        carrier_id = self.carrier_combo.currentData()
        carrier = next(item for item in ARMOR_CARRIERS if item.id == carrier_id)
        search_text = self.plate_search_input.text().strip().casefold() if hasattr(self, "plate_search_input") else ""
        self.plate_combo.blockSignals(True)
        self.plate_combo.clear()
        for plate in ARMOR_PLATES:
            haystack = f"{plate.name} {plate.name_zh} {plate.material.value} {plate.armor_class}".casefold()
            if (slot in plate.slots
                    and (not search_text or search_text in haystack)
                    and (not self.plate_class_filter.currentData()
                         or plate.armor_class == self.plate_class_filter.currentData())
                    and (not self.plate_material_filter.currentData()
                         or plate.material.value == self.plate_material_filter.currentData())):
                label = (
                    f"{plate.display_name(self.i18n.locale)} · "
                    + self._t("{armor_class} 级", armor_class=plate.armor_class)
                    + f" · {plate.durability:g}"
                )
                self.plate_combo.addItem(
                    QIcon(str(self._armor_plate_icon(plate.id, plate.material))),
                    label,
                    plate.id,
                )
        default_plate = carrier.defaults.get(slot)
        for index in range(self.plate_combo.count()):
            if self.plate_combo.itemData(index) == default_plate:
                self.plate_combo.setCurrentIndex(index)
                break
        self.plate_combo.blockSignals(False)
        self._armor_plate_changed()

    def _armor_plate_icon(self, plate_id: str, material: ArmorMaterial) -> Path:
        path = resource_path("items", "armor-live", f"{plate_id}.webp")
        if path.exists():
            return path
        return resource_path("items", "armor", "armor-placeholder.svg")

    def _armor_plate_changed(self, *_args) -> None:
        plate_id = self.plate_combo.currentData()
        if not plate_id:
            return
        plate = armor_plate_by_id(plate_id)
        self.layer_name_input.setText(plate.display_name(self.i18n.locale))
        self.manual_armor_class.setValue(plate.armor_class)
        self.manual_max_durability.setValue(plate.durability)
        self.manual_repaired_durability.setValue(plate.durability)
        self.manual_current_durability.setValue(plate.durability)
        for button in self.material_group.buttons():
            if button.property("material") == plate.material:
                button.setChecked(True)
        for button in self.armor_type_group.buttons():
            if ArmorLayerType(button.property("armor_type")) == plate.layer_type:
                button.setChecked(True)
        self.manual_blunt.setValue(round(plate.blunt_throughput * 100, 2))

    def _confirm_armor_layer(self) -> None:
        index = self._editing_layer
        if index is not None and not 0 <= index < len(self.layers):
            self._editing_layer = None
            return
        if index is None and len(self.layers) >= 12:
            QMessageBox.information(self, self._t("护甲层数"), self._t("最多允许 12 层，请编辑或删除已有层。"))
            return
        material = ArmorMaterial(self.material_group.checkedButton().property("material"))
        layer_type = ArmorLayerType(self.armor_type_group.checkedButton().property("armor_type"))
        maximum = self.manual_max_durability.value()
        repaired = min(maximum, self.manual_repaired_durability.value())
        title = self.layer_name_input.text().strip() or "Custom armor"
        preset_id = self.plate_combo.currentData()
        if preset_id:
            preset = armor_plate_by_id(preset_id)
            if (title == preset.display_name(self.i18n.locale)
                    and (preset.armor_class != self.manual_armor_class.value()
                         or preset.material != material or preset.durability != maximum
                         or layer_type != preset.layer_type)):
                title = "Custom / " + title
        import uuid
        layer = ArmorLayer(
            id=self.layers[index].id if index is not None else "custom-" + uuid.uuid4().hex[:12],
            name=title, layer_type=layer_type, armor_class=self.manual_armor_class.value(),
            current_durability=min(self.manual_current_durability.value(), repaired),
            displayed_max_durability=repaired, original_max_durability=maximum,
            material=material, destructibility=MATERIAL_DESTRUCTIBILITY[material.value],
            blunt_throughput=self.manual_blunt.value()/100,
            is_hard_armor=layer_type != ArmorLayerType.SOFT,
            protection_zones=(str(self.body_part.currentData()),),
            enabled=self.layers[index].enabled if index is not None else True,
        )
        if index is None:
            self.layers.append(layer)
            selected = len(self.layers)-1
        else:
            self.layers[index] = layer
            selected = index
        self._editing_layer = None
        self._refresh_layers()
        self.layer_table.selectRow(selected)
        self._load_durability_controls(layer)
        self._schedule_analysis()

    def _refresh_layers(self) -> None:
        previous_row = self.layer_table.currentRow()
        self.layer_table.blockSignals(True)
        self.layer_table.setRowCount(len(self.layers))
        path_parts = []
        for row, layer in enumerate(self.layers):
            values = (
                str(row + 1),
                self._t(layer.name),
                str(layer.armor_class),
                self._material_text(layer.material.value),
                f"{layer.current_durability:.1f}/{layer.displayed_max_durability:.1f}/{layer.original_max_durability:.1f}",
                self._t("启用") if layer.enabled else self._t("停用"),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column in (0, 2, 4):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.layer_table.setItem(row, column, item)
            path_parts.append(
                f"{row + 1}. {self._t(layer.name)}  "
                f"{layer.current_durability:.0f}/{layer.original_max_durability:.0f}"
                + ("" if layer.enabled else self._t("（停用）"))
            )
        self.layer_table.blockSignals(False)
        self.empty_result_panel.setVisible(not self.layers)
        self.result_tabs.setVisible(bool(self.layers))
        self.path_summary.setText("\n".join(path_parts) if path_parts else self._t("尚未添加护甲"))
        self.path_summary.setVisible(not self.layers)
        self.confirm_layer_button.setText(
            self._t("确认并添加为第 {layer} 层", layer=len(self.layers) + 1)
        )
        selected_row = min(max(previous_row, 0), len(self.layers) - 1) if self.layers else -1
        self._rebuild_inline_layers(selected_row)
        if self.layers:
            self.layer_table.selectRow(selected_row)
            self._load_durability_controls(self.layers[selected_row])
        else:
            self.durability_spin.setRange(0, 0)
            self.durability_label.setText(self._t("请先添加护甲"))

    def _rebuild_inline_layers(self, selected_row: int) -> None:
        while self.inline_layer_layout.count():
            item = self.inline_layer_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                if isinstance(widget, QAbstractButton):
                    self.inline_layer_group.removeButton(widget)
                widget.deleteLater()
        self.inline_layer_host.setVisible(bool(self.layers))
        for row, layer in enumerate(self.layers):
            disabled_tag = "" if layer.enabled else self._t("（停用）")
            text = (
                f"{row + 1}. {self._t(layer.name)}  ·  "
                f"C{layer.armor_class} {layer.current_durability:.0f}/{layer.original_max_durability:.0f}"
                f"{disabled_tag}"
            )
            button = QPushButton(text)
            button.setObjectName("layerRow")
            button.setCheckable(True)
            button.setChecked(row == selected_row)
            button.clicked.connect(lambda _checked=False, idx=row: self._select_inline_layer(idx))
            self.inline_layer_group.addButton(button, row)
            self.inline_layer_layout.addWidget(button)

    def _select_inline_layer(self, row: int) -> None:
        if 0 <= row < len(self.layers):
            self.layer_table.selectRow(row)
            self._load_durability_controls(self.layers[row])
            if self.current_result is not None:
                self._plot_result(self.current_result)

    def _layer_selection_changed(
        self, current_row: int, _current_column: int, _previous_row: int, _previous_column: int
    ) -> None:
        if 0 <= current_row < len(self.layers):
            self._load_durability_controls(self.layers[current_row])

    def _load_durability_controls(self, layer: ArmorLayer) -> None:
        self._updating_durability = True
        self.durability_spin.setRange(0, layer.displayed_max_durability)
        self.durability_spin.setValue(layer.current_durability)
        self.durability_slider.setMaximum(round(layer.displayed_max_durability / layer.original_max_durability * 1000))
        self.durability_slider.setValue(round(layer.true_durability_ratio * 1000))
        self.durability_label.setText(
            self._t("{name}\n当前 {current:g} / 维修 {repaired:g} / 出厂 {original:g} · 实际 {ratio:.1%}",
                    name=self._t(layer.name), current=layer.current_durability,
                    repaired=layer.displayed_max_durability, original=layer.original_max_durability,
                    ratio=layer.true_durability_ratio))
        self._updating_durability = False

    def _durability_changed(self, value: int) -> None:
        if self._updating_durability or not self.layers:
            return
        row = max(0, self.layer_table.currentRow())
        layer = self.layers[row]
        layer.current_durability = min(
            layer.displayed_max_durability, layer.original_max_durability * value / 1000
        )
        self._load_durability_controls(layer)
        self._refresh_layers_without_selection()
        self._schedule_analysis()

    def _durability_spin_changed(self, value: float) -> None:
        if self._updating_durability or not self.layers:
            return
        row = max(0, self.layer_table.currentRow())
        layer = self.layers[row]
        layer.current_durability = min(value, layer.displayed_max_durability)
        self._load_durability_controls(layer)
        self._refresh_layers_without_selection()
        self._schedule_analysis()

    def _set_durability_ratio(self, ratio: float) -> None:
        if not self.layers:
            return
        row = max(0, self.layer_table.currentRow())
        layer = self.layers[row]
        layer.current_durability = min(
            layer.displayed_max_durability, layer.original_max_durability * ratio
        )
        self._refresh_layers()
        self._schedule_analysis()

    def _refresh_layers_without_selection(self) -> None:
        current = self.layer_table.currentRow()
        self._refresh_layers()
        if current >= 0:
            self.layer_table.selectRow(current)

    def _add_layer(self) -> None:
        self._confirm_armor_layer()

    def _edit_layer(self) -> None:
        row = self.layer_table.currentRow()
        if not 0 <= row < len(self.layers):
            return
        self._editing_layer = row
        layer = self.layers[row]
        self.layer_name_input.setText(layer.name)
        self.manual_armor_class.setValue(layer.armor_class)
        self.manual_max_durability.setValue(layer.original_max_durability)
        self.manual_repaired_durability.setValue(layer.displayed_max_durability)
        self.manual_current_durability.setValue(layer.current_durability)
        self.manual_blunt.setValue(layer.blunt_throughput * 100)
        for button in self.material_group.buttons():
            if button.property("material") == layer.material:
                button.setChecked(True)
        for button in self.armor_type_group.buttons():
            if button.property("armor_type") == layer.layer_type:
                button.setChecked(True)
        self.confirm_layer_button.setText(self._t("保存第 {layer} 层（不添加新层）", layer=row + 1))
        self._fit_dialog(self.armor_dialog, max_w=1080, max_h=700)
        self.armor_dialog.show()

    def _remove_layer(self) -> None:
        row = self.layer_table.currentRow()
        if 0 <= row < len(self.layers):
            self.layers.pop(row)
            self._refresh_layers()
            self._schedule_analysis()

    def _move_layer(self, direction: int) -> None:
        row = self.layer_table.currentRow()
        target = row + direction
        if 0 <= row < len(self.layers) and 0 <= target < len(self.layers):
            self.layers[row], self.layers[target] = self.layers[target], self.layers[row]
            self._refresh_layers()
            self.layer_table.selectRow(target)
            self._schedule_analysis()

    def _toggle_layer_enabled(self) -> None:
        row = self.layer_table.currentRow()
        if 0 <= row < len(self.layers):
            self.layers[row].enabled = not self.layers[row].enabled
            self._refresh_layers()
            self._schedule_analysis()

    def _save_preset(self) -> None:
        if self.layers:
            self.database.save_preset(self._t("自定义路径"), tuple(self.layers))

    def _reset_ammo(self) -> None:
        self.global_search.clear()
        ammo = next((item for item in self.database.all_ammo() if item.id == LEGACY_AMMO_IDS["m855a1"]), None)
        if ammo is None:
            ammo = self.database.all_ammo()[0]
        self._set_selected_ammo(ammo)

    def _reset_armor(self) -> None:
        self.layers = []
        self._refresh_layers()
        self._set_empty_result_state()
        self.conclusion.setText(self._t("选择弹药后，使用护甲预设或打开路径编辑器添加第一层。"))
        self._schedule_analysis()

    def _reset_all(self) -> None:
        self.distance_decay.setChecked(False)
        self.body_part.setCurrentIndex(0)
        self.distance.setValue(0)
        self.shots.setValue(3)
        self._reset_ammo()
        self._reset_armor()

    def _scenario(self, iterations: int | None = None) -> ShotScenario:
        if not self.selected_ammo or not self.layers:
            raise ValueError(self._t("请先选择弹药并添加护甲"))
        return ShotScenario(ammo=self.selected_ammo,
            armor_layers=tuple(layer.clone() for layer in self.layers),
            body_part=BodyPart(self.body_part.currentData()), distance_m=self.distance.value(),
            shot_count=self.shots.value(), enable_distance_decay=self.distance_decay.isChecked(),
            simulation_iterations=iterations or self.iterations.currentData(), random_seed=20260916)

    def _schedule_analysis(self, *_args) -> None:
        if self._restoring_session:
            return
        self._save_session()
        self._invalidate_worker()
        self.current_result = None
        self.current_scenario = None
        if hasattr(self, "status"):
            self.status.setText(self._t("参数已变更，正在重新计算；旧结果不可导出。"))
        self._analysis_timer.start()

    def _analyze(self) -> None:
        if not self.selected_ammo or not self.layers:
            self._set_empty_result_state()
            return
        try:
            scenario = self._scenario(2048)
            if scenario.shot_count == 1 and scenario.ammo.projectile_count == 1:
                from .engine import analyze
                self.current_scenario = scenario
                self._show_result(analyze(scenario, self.ruleset))
            else:
                self._launch_worker(scenario, preview=True)
        except ValueError as exc:
            self.status.setText(str(exc))

    def _show_result(self, result) -> None:
        self.current_result = result
        self.empty_result_panel.hide()
        self.result_tabs.show()
        self.penetration_metric.setStyleSheet("")
        self.penetration_metric.setText(f"{result.final_penetration_probability:.1%}")
        self.conclusion.setText(result_summary(result, self.shots.value(), self._t))
        horizon = min(3, len(result.penetration_probability_by_shot))
        self.result_labels["three"].setText(self._t("前 {shots} 发内至少穿透一次", shots=horizon))
        self.result_values["three"].setText(self._t("{probability:.1%}（{shots} 发内）", probability=result.three_shot_penetration_probability, shots=horizon))
        first = result.expected_first_penetration_shot
        self.result_values["first"].setText(f"{first:.2f}" if first is not None else "—")
        self.result_values["health"].setText(f"{result.expected_health_damage:.2f}")
        self.result_values["blunt"].setText(f"{result.expected_blunt_damage:.2f}")
        self.result_values["kill"].setText(f"{result.kill_probability_by_shot[-1]:.1%}"
            if result.kill_probability_by_shot else self._t("不预测"))
        self.result_values["confidence"].setText(self._t(result.confidence.value))
        low, high = result.penetration_confidence_interval
        sampling = (self._t("抽样 {count:,} 次，首发概率 95% 区间 {low:.1%}–{high:.1%}", count=result.sample_count, low=low, high=high)
                    if result.sample_count else self._t("首颗弹丸解析期望（无抽样误差）"))
        self.result_context.setText(self._t("{ruleset}\n数据：{data}", ruleset=result.ruleset_version, data=result.data_version))
        conditional = result.conditional_penetrating_damage
        conditional_text = f"{conditional:.2f}" if conditional is not None else "—"
        self.audit_summary_label.setText(
            f"{sampling}  ·  "
            + self._t(
                "首穿 {prob} · 整轮期望伤 {dmg:.1f}",
                prob=f"{result.final_penetration_probability:.1%}",
                dmg=result.expected_burst_total_damage,
            )
        )
        self.audit_context.setText(
            self._t("成功穿透时首发肉伤合计：{damage}\n", damage=conditional_text)
            + sampling + "\n"
            + self._t("整轮总伤害期望 {damage:.2f}；上方肉伤/钝伤仅指首发。首穿均值仅统计本轮内发生穿透的轨迹。", damage=result.expected_burst_total_damage)
            + "\n" + self._t("霰弹全部弹丸命中同一路径，逐颗结算。游戏模型仍是社区近似，不含跳弹/碎裂/黑肢扩散。")
            + ("\n" + "\n".join(self._t(warning) for warning in result.warnings[:-1]) if len(result.warnings)>1 else ""))
        self._fill_layer_results(result)
        self._fill_burst_results(result)
        self._plot_result(result)
        if self.result_tabs.currentIndex() == 3:
            self._refresh_compare()
        self.status.setText(self._t("计算完成 · 参数、曲线和导出对应同一快照。"))

    def _set_empty_result_state(self) -> None:
        self.current_result = None
        self.current_scenario = None
        self.empty_result_panel.show()
        self.result_tabs.hide()
        self.penetration_metric.setStyleSheet(
            "font-size: 28px; font-weight: 800; color: #ecc26a;"
        )
        self.penetration_metric.setText(self._t("请选择护甲"))
        self.conclusion.setText(
            self._t("选择弹药后，使用护甲预设或打开路径编辑器添加第一层。")
        )
        if hasattr(self, "audit_summary_label"):
            self.audit_summary_label.setText("")
        for value in self.result_values.values():
            value.setText("—")

    def _fill_layer_results(self, result) -> None:
        self.layer_result_table.setRowCount(len(result.layer_results))
        for row, layer in enumerate(result.layer_results):
            values = (
                self._t(layer.name),
                f"{layer.conditional_penetration_probability:.1%}",
                f"{layer.cumulative_penetration_probability:.1%}",
                f"{layer.stop_probability:.1%}",
                f"{layer.expected_durability_loss:.2f}",
                f"{layer.remaining_damage:.1f}",
                f"{layer.remaining_penetration:.1f}",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column > 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.layer_result_table.setItem(row, column, item)

    def _fill_burst_results(self, result) -> None:
        probabilities = result.penetration_probability_by_shot
        self.burst_table.setRowCount(len(probabilities))
        for row, probability in enumerate(probabilities):
            snapshot = result.durability_timeline[min(row + 1, len(result.durability_timeline) - 1)]
            kill = result.kill_probability_by_shot[row] if row < len(result.kill_probability_by_shot) else None
            values = (
                str(row + 1),
                f"{probability:.1%}",
                f"{kill:.1%}" if kill is not None else "—",
                " / ".join(f"{value:.1f}" for value in snapshot.durability),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column < 3:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.burst_table.setItem(row, column, item)

    def _plot_result(self, result) -> None:
        self.plot.clear()
        self.durability_plot.clear()
        self.durability_sweep.clear()
        shots = list(range(1, len(result.penetration_probability_by_shot)+1))
        self.plot.plot(shots, [100*p for p in result.penetration_probability_by_shot],
                       pen=pg.mkPen("#efc36a", width=2), symbol="o")
        scenario = self.current_scenario
        if scenario is None:
            return
        active = [layer for layer in scenario.armor_layers if layer.enabled]
        for index, layer in enumerate(active):
            self.durability_plot.plot(
                [snapshot.shot for snapshot in result.durability_timeline],
                [snapshot.durability[index] for snapshot in result.durability_timeline],
                name=f"{index+1}. {self._t(layer.name)}", pen=pg.intColor(index, hues=max(3,len(active))))
        # Exact probability for the first pellet. Do not describe this as a full shell curve.
        row = self.layer_table.currentRow()
        if not 0 <= row < len(scenario.armor_layers):
            row = 0
        if not scenario.armor_layers:
            return
        from .engine import analyze
        target = scenario.armor_layers[row]
        xs = [target.displayed_max_durability*i/100 for i in range(101)]
        ys = []
        for value in xs:
            layers = [layer.clone() for layer in scenario.armor_layers]
            layers[row].current_durability = value
            single = replace(scenario, ammo=replace(scenario.ammo, projectile_count=1),
                             shot_count=1, armor_layers=tuple(layers))
            ys.append(analyze(single, self.ruleset).final_penetration_probability * 100)
        self.durability_sweep.plot(xs, ys, pen=pg.mkPen("#82c690", width=2))
        self.durability_sweep.addLine(x=target.current_durability, pen=pg.mkPen("#efc36a"))

    def _run_simulation(self) -> None:
        self._analysis_timer.stop()
        try:
            scenario = self._scenario(self.iterations.currentData())
            self._launch_worker(scenario, preview=False)
        except ValueError as exc:
            QMessageBox.information(self, self._t("无法模拟"), str(exc))

    def _invalidate_worker(self) -> None:
        # A synchronous preview or empty state won't start another worker.
        # Release the current controls now; late signals still carry the old ID.
        self._generation += 1
        if self.worker is not None:
            self.worker.cancelled = True
            self._release_worker_controls()

    def _release_worker_controls(self) -> None:
        self.progress.hide()
        self.simulate_button.setEnabled(True)
        self.worker = None

    def _ruleset_changed(self) -> None:
        self.ruleset = (
            ExperimentalRuleset()
            if self.ruleset_combo.currentData() == "experimental"
            else CurrentApproximation()
        )
        self._schedule_analysis()

    def _toggle_lab(self, checked: bool | None = None) -> None:
        self._lab_mode = self.mode_button.isChecked() if checked is not None else not self._lab_mode
        self.mode_button.setChecked(self._lab_mode)
        self.mode_button.setText(self._t("实验室" if self._lab_mode else "快速"))
        self.advanced_button.setChecked(self._lab_mode)
        self._toggle_advanced(self._lab_mode)

    def _toggle_advanced(self, checked: bool) -> None:
        self.advanced_panel.setVisible(checked)
        self.advanced_button.setText(self._t("距离与高级参数  ⌄" if checked else "距离与高级参数  ›"))

    def _toggle_compact(self) -> None:
        self.input_panel.setVisible(not self.input_panel.isVisible())

    def _toggle_pin(self) -> None:
        self.setWindowFlag(
            Qt.WindowType.WindowStaysOnTopHint,
            not bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint),
        )
        self.show()

    def _focus_results(self) -> None:
        self.results_panel.setFocus()

    def _tab_changed(self, index: int) -> None:
        if index == 3:
            self._refresh_compare()

    def _refresh_compare(self) -> None:
        if not self.layers:
            return
        from .engine import analyze

        self.compare_table.setHorizontalHeaderLabels(
            [self._t(label) for label in ("弹药", "口径", "首颗穿透", "每发弹丸数", "穿深", "首颗期望肉伤")]
        )
        query = self.compare_search.text().strip() if hasattr(self, "compare_search") else ""
        selected_caliber = self.compare_caliber.currentData() if hasattr(self, "compare_caliber") else ""
        if selected_caliber == "__current__" and self.selected_ammo is not None:
            selected_caliber = display_caliber(self.selected_ammo.caliber)
        favorites_only = (
            self.compare_favorites_only.isChecked()
            if hasattr(self, "compare_favorites_only")
            else False
        )
        ammo_items = self.database.search_ammo(query, selected_caliber or "", self.i18n.locale)
        if favorites_only:
            ammo_items = [item for item in ammo_items if self.database.is_favorite(item.id)]

        base_scenario = self._scenario()
        scored = []
        for ammo in ammo_items:
            scenario = replace(base_scenario, ammo=replace(ammo, projectile_count=1), shot_count=1)
            result = analyze(scenario, self.ruleset)
            scored.append((ammo, result))

        # Default ranking: highest penetration probability first, then expected damage and pen power
        scored.sort(
            key=lambda pair: (
                -pair[1].final_penetration_probability,
                -pair[1].expected_health_damage,
                -pair[0].penetration_power,
                pair[0].short_name.casefold(),
            )
        )

        selected_id = self.selected_ammo.id if self.selected_ammo else None
        highlight_bg = QBrush(QColor("#262218"))
        self.compare_table.setSortingEnabled(False)
        self.compare_table.setRowCount(len(scored))
        for row, (ammo, result) in enumerate(scored):
            pen_pct = result.final_penetration_probability * 100.0
            is_selected = ammo.id == selected_id
            marker = "● " if is_selected else ("★ " if self.database.is_favorite(ammo.id) else "")
            name_item = QTableWidgetItem(f"{marker}{ammo.short_name}")
            name_item.setData(Qt.ItemDataRole.UserRole, ammo.id)
            name_item.setToolTip(ammo.display_name(self.i18n.locale))
            caliber_item = QTableWidgetItem(display_caliber(ammo.caliber))
            pen_item = NumericTableWidgetItem(f"{pen_pct:.1f}%", pen_pct)
            if pen_pct >= 80.0:
                pen_item.setForeground(QBrush(QColor("#62d190")))
            elif pen_pct >= 40.0:
                pen_item.setForeground(QBrush(QColor("#ecc26a")))
            else:
                pen_item.setForeground(QBrush(QColor("#929fad")))
            pellets_item = NumericTableWidgetItem(str(ammo.projectile_count), ammo.projectile_count)
            pen_power_item = NumericTableWidgetItem(f"{ammo.penetration_power:g}", ammo.penetration_power)
            dmg_item = NumericTableWidgetItem(
                f"{result.expected_health_damage:.1f}", result.expected_health_damage
            )
            row_items = (name_item, caliber_item, pen_item, pellets_item, pen_power_item, dmg_item)
            for col, item in enumerate(row_items):
                if is_selected:
                    item.setBackground(highlight_bg)
                self.compare_table.setItem(row, col, item)
        self.compare_table.setSortingEnabled(True)
        self.compare_table.sortItems(2, Qt.SortOrder.DescendingOrder)

    def _use_compare_ammo(self, row: int, _column: int) -> None:
        item_id = self.compare_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        self._select_ammo_by_id(item_id)

    def _export(self, kind: str) -> None:
        if self.current_result is None or self.current_scenario is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            self._t("导出结果"),
            f"tarkov-result.{kind}",
            f"{kind.upper()} (*.{kind})",
        )
        if not path:
            return
        if kind == "csv":
            export_csv(Path(path), self.current_scenario, self.current_result)
        else:
            export_json(Path(path), self.current_scenario, self.current_result)
        self.status.setText(self._t("已导出 {path}", path=path))

    def _cache_store(self) -> SnapshotStore:
        return SnapshotStore(default_database_path().parent / "data")

    def _apply_snapshot(self, snapshot: dict) -> None:
        self.database.apply_ammo_snapshot(snapshot)
        self.data_version_label.setText(snapshot["snapshot_id"])
        self._refresh_ammo()
        # Sync must update the chosen item even when a search currently hides it.
        selected = self.selected_ammo
        if selected is not None and selected.source_version != "manual-override":
            current = next((a for a in self.database.all_ammo() if a.id == selected.id), None)
            if current is not None and current != selected:
                self._set_selected_ammo(current)

    def _load_cached_snapshot(self) -> None:
        store = self._cache_store()
        snapshot = store.read()
        if snapshot:
            try:
                self._apply_snapshot(snapshot)
            except ValueError as exc:
                self.status.setText(str(exc))
                return
            self.sync_button.setText(self._t("数据 · {status}", status=self._t(store.status())))
        if store.should_sync():
            self.sync_button.setText(self._t("数据 · 可更新"))
            if os.getenv("QT_QPA_PLATFORM") != "offscreen":
                self._sync_now(force=False)

    def _sync_now(self, *_args, force: bool = True) -> None:
        if self.sync_worker:
            return
        self.sync_button.setEnabled(False)
        self.sync_button.setText(self._t("数据 · 同步中…"))
        self.sync_worker = SyncWorker(self._cache_store(), force)
        self.sync_worker.signals.result.connect(self._sync_finished)
        self.thread_pool.start(self.sync_worker)

    def _sync_finished(self, report) -> None:
        self.sync_button.setEnabled(True)
        self.sync_worker = None
        self.sync_button.setText(self._t("数据 · 保留旧版"))
        if report.ok:
            snapshot = self._cache_store().read()
            if not snapshot:
                self.status.setText(self._t("数据 · 保留旧版"))
                return
            try:
                self._apply_snapshot(snapshot)
            except ValueError as exc:
                self.status.setText(str(exc))
                return
            self.sync_button.setText(self._t("数据 · 已更新"))
        self.status.setText(report.message)

    def _show_data_settings(self) -> None:
        store = self._cache_store()
        snapshot = store.read()
        dialog = QDialog(self)
        dialog.setWindowTitle("设置与数据管理")
        dialog.resize(760, 520)
        layout = QVBoxLayout(dialog)
        tabs = QTabWidget()
        overview = QWidget()
        form = QFormLayout(overview)
        language_combo = QComboBox()
        language_combo.addItem("简体中文", "zh_CN")
        language_combo.addItem("English", "en_US")
        language_combo.setCurrentIndex(max(0, language_combo.findData(self.i18n.locale)))
        language_combo.currentIndexChanged.connect(
            lambda: self._change_language(str(language_combo.currentData()))
        )
        form.addRow("语言", language_combo)
        form.addRow("状态", QLabel(store.status()))
        latest_audit = BUNDLED_CATALOG.get("audit", {}).get("latest_refresh", {})
        form.addRow("游戏版本", QLabel(str(latest_audit.get("game_version", "1.3.5.1.48982"))))
        form.addRow("数据模式", QLabel("PvP 正式版"))
        form.addRow("核验时间", QLabel(str(latest_audit.get("reviewed_at_local", latest_audit.get("reviewed_at", DATA_VERSION[-10:])))))
        form.addRow(
            "当前快照",
            QLabel(snapshot.get("snapshot_id") if snapshot else DATA_VERSION),
        )
        form.addRow(
            "最近同步",
            QLabel(snapshot.get("created_at") if snapshot else "尚未在线同步"),
        )
        form.addRow(
            "记录数",
            QLabel(
                str(len(snapshot.get("ammo", [])) if snapshot else len(self.database.all_ammo()))
            ),
        )
        form.addRow("策略", QLabel("6 小时间隔 · 48 小时过期 · 校验失败保留旧版"))
        tabs.addTab(overview, "概览")
        source_table = QTableWidget(0, 5)
        source_table.setHorizontalHeaderLabels(["来源", "优先级", "记录数", "抓取时间", "URL"])
        sources = snapshot.get("sources", []) if snapshot else []
        source_table.setRowCount(len(sources))
        for row, source in enumerate(sources):
            for column, key in enumerate(
                ("source", "priority", "record_count", "fetched_at", "url")
            ):
                source_table.setItem(row, column, QTableWidgetItem(str(source.get(key, ""))))
        source_table.resizeColumnsToContents()
        tabs.addTab(source_table, "来源清单")
        conflict_table = QTableWidget(0, 6)
        conflict_table.setHorizontalHeaderLabels(
            ["ID", "字段", "采用值", "采用来源", "拒绝值", "拒绝来源"]
        )
        conflicts = snapshot.get("conflicts", []) if snapshot else []
        if not conflicts:
            for item in BUNDLED_CATALOG.get("conflicts", []):
                conflicts.append(
                    {
                        "id": item.get("id", ""),
                        "field": item.get("field", ""),
                        "chosen": item.get("retained_value", item.get("wiki", "")),
                        "chosen_source": "tarkov.dev (PvP)",
                        "rejected": item.get("fandom_wiki", item.get("chart", "")),
                        "rejected_source": item.get("status", "wiki/chart"),
                    }
                )
        conflict_table.setRowCount(len(conflicts))
        for row, conflict in enumerate(conflicts):
            for column, key in enumerate(
                (
                    "id",
                    "field",
                    "chosen",
                    "chosen_source",
                    "rejected",
                    "rejected_source",
                )
            ):
                conflict_table.setItem(row, column, QTableWidgetItem(str(conflict.get(key, ""))))
        conflict_table.resizeColumnsToContents()
        tabs.addTab(
            conflict_table,
            self._t("冲突记录 ({count})", count=len(conflicts)),
        )
        layout.addWidget(tabs)
        actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        actions.rejected.connect(dialog.reject)
        layout.addWidget(actions)
        self._translate_widget_tree(dialog)
        dialog.exec()

    def _restore_settings(self) -> None:
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

    def closeEvent(self, event) -> None:
        self._startup_sync_timer.stop()
        self._analysis_timer.stop()
        self._ammo_icon_refresh_timer.stop()
        self._invalidate_worker()
        self._save_session()
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(event)

    def _save_session(self) -> None:
        if self._restoring_session or self.selected_ammo is None:
            return
        self.database.save_session({"schema_version": 1, "ammo": asdict(self.selected_ammo),
            "armor_layers": [asdict(layer) for layer in self.layers],
            "distance_m": self.distance.value(), "shot_count": self.shots.value(),
            "body_part": str(self.body_part.currentData()),
            "enable_distance_decay": self.distance_decay.isChecked(),
            "ruleset": self.ruleset_combo.currentData(),
            "simulation_iterations": self.iterations.currentData(), "random_seed": 20260916})

    def _restore_session(self) -> None:
        from tarkov_sim_core.validation import parse_scenario_payload

        try:
            payload = self.database.load_session()
            if payload is None:
                return
            restored, errors = parse_scenario_payload(payload)
            if restored is None:
                raise ValueError(errors)
            if restored.distance_m > self.distance.maximum():
                raise ValueError("Saved distance exceeds the desktop control range")
        except (ValueError, TypeError, RecursionError) as exc:
            self.database.preserve_invalid_session()
            LOGGER.warning("Saved session retained but cannot be restored: %s", exc)
            return
        # Resolve current catalogue values for real items; custom overrides retain their inputs.
        selected = next((item for item in self.database.all_ammo() if item.id == restored.ammo.id), restored.ammo)
        self._set_selected_ammo(selected)
        self.layers = [layer.clone() for layer in restored.armor_layers]
        self.distance.setValue(round(restored.distance_m))
        self.shots.setValue(restored.shot_count)
        self.body_part.setCurrentIndex(max(0, self.body_part.findData(restored.body_part)))
        self.distance_decay.setChecked(restored.enable_distance_decay)
        self.ruleset_combo.setCurrentIndex(max(0, self.ruleset_combo.findData(payload.get("ruleset", "current"))))
        self.iterations.setCurrentIndex(max(0, self.iterations.findData(restored.simulation_iterations)))
        self._refresh_layers()


    def _launch_worker(self, scenario: ShotScenario, *, preview: bool) -> None:
        self._invalidate_worker()
        generation = self._generation
        worker = SimulationWorker(scenario, self.ruleset)
        self.worker = worker
        self._running_workers[generation] = worker
        worker.signals.progress.connect(lambda value: self.progress.setValue(value)
            if generation == self._generation else None)
        worker.signals.result.connect(lambda result: self._accept_worker_result(generation, scenario, result, preview))
        worker.signals.error.connect(lambda error: self.status.setText(error)
            if generation == self._generation else None)
        worker.signals.finished.connect(lambda: self._finish_generation(generation))
        self.progress.setValue(0)
        self.progress.show()
        self.simulate_button.setEnabled(False)
        self.thread_pool.start(worker)

    def _accept_worker_result(self, generation, scenario, result, preview) -> None:
        if generation != self._generation:
            return
        if preview:
            result.method = "seeded-trajectory-preview"
        self.current_scenario = scenario
        self._show_result(result)

    def _finish_generation(self, generation) -> None:
        self._running_workers.pop(generation, None)
        if generation == self._generation:
            self._release_worker_controls()

    def _limit_editor_durability(self, *_args) -> None:
        original = self.manual_max_durability.value()
        self.manual_repaired_durability.setMaximum(original)
        self.manual_current_durability.setMaximum(self.manual_repaired_durability.value())

    def _fit_dialog(self, dialog, *, max_w: int = 1040, max_h: int = 740) -> None:
        area = self.screen().availableGeometry()
        dialog.resize(
            min(max_w, max(640, self.width() - 40), area.width() - 24),
            min(max_h, max(520, self.height() - 40), area.height() - 48),
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not hasattr(self, "splitter"):
            return
        narrow = self.width() < 850
        desired = Qt.Orientation.Vertical if narrow else Qt.Orientation.Horizontal
        if self.splitter.orientation() != desired:
            self.splitter.setOrientation(desired)
            self.splitter.setSizes(
                [int(self.height() * 0.48), int(self.height() * 0.52)]
                if narrow
                else [370, max(520, self.width() - 390)]
            )
        elif not narrow and self.width() >= 1400:
            # Keep left rail focused and give wide 2K monitors generous space for results & comparison
            left_w = min(410, max(350, int(self.width() * 0.22)))
            self.splitter.setSizes([left_w, max(600, self.width() - left_w - 24)])
        self.brand_label.setVisible(self.width() >= 760)
        self.data_version_label.setVisible(self.width() >= 640)
        self.input_panel.setMinimumWidth(0)
        self.results_panel.setMinimumWidth(0)
        # Initial show/resize happens before the child scroll viewport is laid out.
        # Reflow on the next event turn using its actual width, not the stale width.
        QTimer.singleShot(0, self._reflow_result_cards)

    def _reflow_result_cards(self) -> None:
        if hasattr(self, "common_buttons"):
            columns = 1 if self.results_scroll.width() < 480 else 3
            for index, button in enumerate(self.common_buttons):
                self.common_grid.addWidget(button, index//columns, index%columns)
        if hasattr(self, "metric_cards"):
            columns = 1 if self.results_scroll.width() < 480 else (2 if self.results_scroll.width() < 800 else 3)
            for index, card in enumerate(self.metric_cards):
                self.metric_grid.addWidget(card, index//columns, index%columns)


def create_application(database: Database) -> tuple[QApplication, MainWindow]:
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("EFT Calculator")
    app.setOrganizationName("EFTCalculator")
    font_path = Path("C:/Windows/Fonts/msyh.ttc")
    if font_path.exists():
        QFontDatabase.addApplicationFont(str(font_path))
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setWindowIcon(QIcon(str(resource_path("icons", "app-icon.png"))))
    return app, MainWindow(database)
