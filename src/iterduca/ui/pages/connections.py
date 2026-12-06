from __future__ import annotations

import json

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, pyqtSignal
from iterduca.services.connection_view import connection_id, non_negative_int

from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)


class ConnectionTableModel(QAbstractTableModel):
    HEADERS = ("Host", "Process", "Network", "Chains", "Rule", "Upload", "Download")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []
        self.visible = []
        self.query = ""
        self.sort_column = 0
        self.sort_order = Qt.SortOrder.AscendingOrder
        self.upload = 0
        self.download = 0

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.visible)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if (role == Qt.ItemDataRole.DisplayRole and
                orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.HEADERS)):
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.visible):
            return None
        row = self.visible[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return row[1][index.column()]
        if role == Qt.ItemDataRole.UserRole:
            return row[0]
        if role == Qt.ItemDataRole.TextAlignmentRole and index.column() >= 5:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def replace(self, payload):
        raw = payload.get("connections", [])
        rows = []
        for item in raw if isinstance(raw, list) else []:
            if not isinstance(item, dict):
                continue
            meta = item.get("metadata", {})
            meta = meta if isinstance(meta, dict) else {}
            chains = item.get("chains", [])
            upload = non_negative_int(item.get("upload", 0))
            download = non_negative_int(item.get("download", 0))
            values = (
                str(meta.get("host") or meta.get("destinationIP") or ""),
                str(meta.get("process") or meta.get("processPath") or ""),
                str(meta.get("network") or ""),
                " → ".join(map(str, chains)) if isinstance(chains, list) else "",
                str(item.get("rule") or ""),
                ConnectionsPage._format_bytes(upload),
                ConnectionsPage._format_bytes(download),
            )
            keys = tuple(value.casefold() for value in values[:5]) + (upload, download)
            rows.append((item, values, keys, " ".join(values).casefold()))
        self.beginResetModel()
        self.rows = rows
        self._rebuild()
        self.endResetModel()

    def _rebuild(self):
        self.visible = [row for row in self.rows if self.query in row[3]]
        if self.sort_column >= 0:
            self.visible.sort(
                key=lambda row: row[2][self.sort_column],
                reverse=self.sort_order == Qt.SortOrder.DescendingOrder,
            )
        self.upload = sum(row[2][5] for row in self.visible)
        self.download = sum(row[2][6] for row in self.visible)

    def set_query(self, query):
        self.beginResetModel()
        self.query = query.strip().casefold()
        self._rebuild()
        self.endResetModel()

    def sort(self, column, order=Qt.SortOrder.AscendingOrder):
        if not -1 <= column < len(self.HEADERS):
            return
        self.beginResetModel()
        self.sort_column, self.sort_order = column, order
        self._rebuild()
        self.endResetModel()

    def payload_at(self, row):
        return self.visible[row][0] if 0 <= row < len(self.visible) else None

    def index_of(self, selected_id):
        if not selected_id:
            return -1
        return next((i for i, row in enumerate(self.visible)
                     if connection_id(row[0]) == selected_id), -1)


class ConnectionsPage(QWidget):
    refresh_requested = pyqtSignal()
    close_selected_requested = pyqtSignal(str)
    close_visible_requested = pyqtSignal(object)
    close_all_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)

        title = QLabel("Connections")
        title.setObjectName("Title")
        layout.addWidget(title)

        actions = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search host, process, rule, chain or network")
        self.search.textChanged.connect(self._apply_filter)
        refresh = QPushButton("Refresh")
        close_selected = QPushButton("Close selected")
        close_visible = QPushButton("Close visible")
        close_all = QPushButton("Close all")
        close_all.setObjectName("DangerButton")
        refresh.clicked.connect(self.refresh_requested.emit)
        close_selected.clicked.connect(self._close_selected)
        close_visible.clicked.connect(self._close_visible)
        close_all.clicked.connect(self._close_all)
        actions.addWidget(self.search, 1)
        actions.addWidget(refresh)
        actions.addWidget(close_selected)
        actions.addWidget(close_visible)
        actions.addWidget(close_all)
        layout.addLayout(actions)

        self.summary = QLabel("No active connections.")
        self.summary.setObjectName("Muted")
        layout.addWidget(self.summary)

        self.table = QTableView()
        self.model = ConnectionTableModel(self.table)
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.selectionModel().selectionChanged.connect(self._show_details)
        self.model.modelReset.connect(self._show_details)
        layout.addWidget(self.table, 3)

        detail_label = QLabel("Connection details")
        detail_label.setObjectName("Muted")
        layout.addWidget(detail_label)

        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumBlockCount(400)
        self.details.setPlaceholderText("Select a connection to inspect its metadata.")
        layout.addWidget(self.details, 2)

    def set_connections(self, payload: dict) -> None:
        selected_id = connection_id(self._selected_payload())
        self.model.replace(payload)
        self._restore_selection(selected_id)
        self._update_summary()

    def _restore_selection(self, selected_id: str) -> None:
        row = self.model.index_of(selected_id)
        if row >= 0:
            self.table.selectRow(row)
        else:
            self.table.clearSelection()
            self.details.clear()

    def _close_selected(self) -> None:
        item = self._selected_payload()
        if item is None:
            return
        selected_id = connection_id(item)
        if selected_id:
            self.close_selected_requested.emit(selected_id)

    def _close_visible(self) -> None:
        ids = [
            connection_id(item)
            for item in self._visible_payloads()
        ]
        ids = [value for value in ids if value]
        if not ids:
            return
        answer = QMessageBox.question(
            self,
            "Close visible connections",
            f"Close {len(ids)} currently visible connection(s)?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.close_visible_requested.emit(ids)

    def _close_all(self) -> None:
        total = len(self.model.rows)
        if total <= 0:
            return
        answer = QMessageBox.question(
            self,
            "Close all connections",
            f"Close all {total} active connection(s)?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.close_all_requested.emit()

    def _show_details(self) -> None:
        item = self._selected_payload()
        if item is None:
            self.details.clear()
            return
        self.details.setPlainText(json.dumps(item, ensure_ascii=False, indent=2))

    def _selected_payload(self) -> dict | None:
        selected = self.table.selectionModel().selectedRows()
        return self.model.payload_at(selected[0].row()) if selected else None

    def _apply_filter(self) -> None:
        selected_id = connection_id(self._selected_payload())
        self.model.set_query(self.search.text())
        self._restore_selection(selected_id)
        self._update_summary()

    def _visible_payloads(self) -> list[dict]:
        return [row[0] for row in self.model.visible]

    def _update_summary(self) -> None:
        self.summary.setText(
            f"Showing {len(self.model.visible)}/{len(self.model.rows)} connection(s) · "
            f"Upload {self._format_bytes(self.model.upload)} · "
            f"Download {self._format_bytes(self.model.download)}"
        )

    @staticmethod
    def _number(value: object) -> int:
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _format_bytes(value: object) -> str:
        size = float(ConnectionsPage._number(value))
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024 or unit == "TB":
                return f"{size:.1f} {unit}"
            size /= 1024
        return "0 B"
