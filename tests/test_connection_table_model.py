from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication
import pytest

from iterduca.ui.pages.connections import ConnectionsPage


@pytest.fixture
def page(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    view = ConnectionsPage()
    yield view
    view.close()
    app.processEvents()


def payload(*items):
    return {"connections": [
        {"id": name, "metadata": {"host": name}, "upload": size, "download": size * 2}
        for name, size in items
    ]}


def test_model_sorts_bytes_numerically_and_filters(page):
    page.set_connections(payload(("alpha", 10000), ("beta", 900), ("gamma", 50)))
    page.model.sort(5, Qt.SortOrder.AscendingOrder)
    assert [item["id"] for item in page._visible_payloads()] == ["gamma", "beta", "alpha"]
    page.search.setText("BETA")
    assert page.model.rowCount() == 1
    assert page.model.upload == 900 and page.model.download == 1800
    assert "1/3" in page.summary.text()


def test_selection_restored_by_id_after_refresh(page):
    page.set_connections(payload(("alpha", 100), ("beta", 200)))
    page.table.selectRow(page.model.index_of("beta"))
    assert page._selected_payload()["id"] == "beta"
    page.set_connections(payload(("beta", 300), ("alpha", 100)))
    assert page._selected_payload()["id"] == "beta"
    assert page._selected_payload()["upload"] == 300
    page.set_connections(payload(("alpha", 100)))
    assert page._selected_payload() is None


def test_close_selected_uses_filtered_payload_id(page):
    page.set_connections(payload(("alpha", 100), ("beta", 200)))
    page.search.setText("beta")
    page.table.selectRow(0)
    closed = []
    page.close_selected_requested.connect(closed.append)
    page._close_selected()
    assert closed == ["beta"]


def test_invalid_rows_and_large_snapshot(page):
    data = payload(*[(f"host-{i}.invalid", i) for i in range(10000)])
    data["connections"].append(None)
    page.set_connections(data)
    assert page.model.rowCount() == 10000
    page.search.setText("host-1.invalid")
    assert page.model.rowCount() == 1
    assert page.model.payload_at(0)["id"] == "host-1.invalid"
    page.set_connections({})
    assert page.model.rowCount() == 0
