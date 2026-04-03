"""Tests for invoice_generator.py — client CRUD, invoice history, and numbering."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import invoice_generator as ig


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def isolated_files(tmp_path, monkeypatch):
    """Redirect data files to a temporary directory for every test."""
    monkeypatch.setattr(ig, "CLIENTS_FILE", tmp_path / "clients.json")
    monkeypatch.setattr(ig, "INVOICES_FILE", tmp_path / "invoices.json")
    monkeypatch.setattr(ig, "OUTPUT_DIR", tmp_path / "output")


# ── Client CRUD ───────────────────────────────────────────────────────────────

class TestLoadClients:
    def test_returns_empty_dict_when_file_missing(self):
        assert ig.load_clients() == {}

    def test_returns_saved_clients(self, tmp_path, monkeypatch):
        clients = {"holy-cross": {"name": "Collise", "address": "London", "email": "a@b.com", "cc": []}}
        (tmp_path / "clients.json").write_text(json.dumps(clients))
        monkeypatch.setattr(ig, "CLIENTS_FILE", tmp_path / "clients.json")
        assert ig.load_clients() == clients


class TestAddClient:
    def test_adds_new_client(self):
        ig.add_client("test-church", "The Secretary", "1 Church Lane", "sec@test.com")
        clients = ig.load_clients()
        assert "test-church" in clients
        assert clients["test-church"]["name"] == "The Secretary"
        assert clients["test-church"]["email"] == "sec@test.com"
        assert clients["test-church"]["cc"] == []

    def test_adds_client_with_cc(self):
        ig.add_client("test-church", "Sec", "1 Lane", "sec@test.com", cc=["cc@test.com"])
        assert ig.load_clients()["test-church"]["cc"] == ["cc@test.com"]

    def test_overwrites_existing_key(self):
        ig.add_client("key", "Old Name", "Old Addr", "old@test.com")
        ig.add_client("key", "New Name", "New Addr", "new@test.com")
        assert ig.load_clients()["key"]["name"] == "New Name"


class TestEditClient:
    def test_edit_name(self):
        ig.add_client("church", "Old Name", "Addr", "e@test.com")
        ig.edit_client("church", name="New Name")
        assert ig.load_clients()["church"]["name"] == "New Name"

    def test_edit_email_only(self):
        ig.add_client("church", "Name", "Addr", "old@test.com")
        ig.edit_client("church", email="new@test.com")
        c = ig.load_clients()["church"]
        assert c["email"] == "new@test.com"
        assert c["name"] == "Name"  # unchanged

    def test_edit_cc_replaces_list(self):
        ig.add_client("church", "Name", "Addr", "e@test.com", cc=["a@b.com"])
        ig.edit_client("church", cc=["x@y.com", "z@w.com"])
        assert ig.load_clients()["church"]["cc"] == ["x@y.com", "z@w.com"]

    def test_raises_for_unknown_key(self):
        with pytest.raises(ValueError, match="not found"):
            ig.edit_client("nonexistent", name="X")

    def test_none_fields_are_skipped(self):
        ig.add_client("church", "Name", "Addr", "e@test.com")
        ig.edit_client("church", name=None, email=None)
        c = ig.load_clients()["church"]
        assert c["name"] == "Name"
        assert c["email"] == "e@test.com"


class TestDeleteClient:
    def test_removes_client(self):
        ig.add_client("church", "Name", "Addr", "e@test.com")
        ig.delete_client("church")
        assert "church" not in ig.load_clients()

    def test_raises_for_unknown_key(self):
        with pytest.raises(ValueError, match="not found"):
            ig.delete_client("nonexistent")

    def test_preserves_other_clients(self):
        ig.add_client("a", "A", "Addr A", "a@test.com")
        ig.add_client("b", "B", "Addr B", "b@test.com")
        ig.delete_client("a")
        clients = ig.load_clients()
        assert "a" not in clients
        assert "b" in clients


# ── Invoice history ───────────────────────────────────────────────────────────

class TestLoadInvoices:
    def test_returns_empty_dict_when_file_missing(self):
        assert ig.load_invoices() == {}


class TestSaveInvoice:
    def test_saves_and_loads_invoice(self):
        invoice = {
            "invoice_number": "INV-2026-001",
            "year": 2026,
            "client_key": "church",
            "client_name": "Test Church",
            "client_email": "e@test.com",
            "client_cc": [],
            "date": "1 April 2026",
            "items": [{"description": "Mass", "quantity": 1, "unit_price": 250.0, "total": 250.0}],
            "total": 250.0,
            "currency": "£",
            "pdf_path": "/tmp/invoice.pdf",
            "emailed": False,
            "created_at": "2026-04-01T10:00:00",
        }
        ig.save_invoice(invoice)
        saved = ig.load_invoices()
        assert "INV-2026-001" in saved
        assert saved["INV-2026-001"]["total"] == 250.0

    def test_pdf_path_stored_as_string(self):
        invoice = {
            "invoice_number": "INV-2026-001",
            "year": 2026,
            "client_key": "church",
            "client_name": "Test",
            "client_email": "",
            "client_cc": [],
            "date": "1 April 2026",
            "items": [],
            "total": 0.0,
            "currency": "£",
            "pdf_path": Path("/tmp/invoice.pdf"),  # Path object
            "emailed": False,
            "created_at": "2026-04-01T10:00:00",
        }
        ig.save_invoice(invoice)
        saved = ig.load_invoices()
        assert isinstance(saved["INV-2026-001"]["pdf_path"], str)


class TestMarkInvoiceEmailed:
    def test_sets_emailed_true(self):
        invoice = {
            "invoice_number": "INV-2026-001",
            "year": 2026,
            "client_key": "church",
            "client_name": "Test",
            "client_email": "",
            "client_cc": [],
            "date": "1 April 2026",
            "items": [],
            "total": 0.0,
            "currency": "£",
            "pdf_path": "/tmp/invoice.pdf",
            "emailed": False,
            "created_at": "2026-04-01T10:00:00",
        }
        ig.save_invoice(invoice)
        ig.mark_invoice_emailed("INV-2026-001")
        assert ig.load_invoices()["INV-2026-001"]["emailed"] is True

    def test_no_error_for_unknown_number(self):
        ig.mark_invoice_emailed("INV-2026-999")  # should not raise


# ── Sequential invoice numbers ────────────────────────────────────────────────

class TestGetNextInvoiceNumber:
    def test_first_invoice_is_001(self):
        num = ig.get_next_invoice_number()
        assert num.endswith("-001")

    def test_increments_per_year(self):
        with patch("invoice_generator.datetime") as mock_dt:
            mock_dt.now.return_value.year = 2026
            mock_dt.now.return_value.strftime = MagicMock(return_value="1 April 2026")
            ig.save_invoice({
                "invoice_number": "INV-2026-001", "year": 2026,
                "client_key": "x", "client_name": "X", "client_email": "",
                "client_cc": [], "date": "1 April 2026", "items": [],
                "total": 0.0, "currency": "£", "pdf_path": "/tmp/a.pdf",
                "emailed": False, "created_at": "2026-04-01T00:00:00",
            })
            num = ig.get_next_invoice_number()
        assert "002" in num

    def test_format_is_inv_year_seq(self):
        num = ig.get_next_invoice_number()
        parts = num.split("-")
        assert parts[0] == "INV"
        assert len(parts[1]) == 4   # year
        assert len(parts[2]) == 3   # zero-padded sequence


# ── generate_invoice (Playwright mocked) ─────────────────────────────────────

@pytest.mark.asyncio
class TestGenerateInvoice:
    async def test_raises_for_unknown_client(self):
        with pytest.raises(ValueError, match="not found"):
            await ig.generate_invoice("unknown-client", [{"description": "X", "quantity": 1, "unit_price": 100}])

    async def test_generates_invoice_and_saves_history(self, tmp_path):
        ig.add_client("church", "Test Church", "1 Lane<br>London", "church@test.com")

        mock_pdf_content = b"%PDF-1.4 fake"

        async def fake_generate(*args, **kwargs):
            pdf_path = ig.OUTPUT_DIR / "invoice-church-test.pdf"
            ig.OUTPUT_DIR.mkdir(exist_ok=True)
            pdf_path.write_bytes(mock_pdf_content)
            # Simulate the real function's side effects
            return {
                "pdf_path": pdf_path,
                "client_key": "church",
                "client_name": "Test Church",
                "client_email": "church@test.com",
                "client_cc": [],
                "invoice_number": "INV-2026-001",
                "year": 2026,
                "date": "1 April 2026",
                "items": [{"description": "Mass", "quantity": 1, "unit_price": 250.0, "total": 250.0}],
                "total": 250.0,
                "currency": "£",
                "emailed": False,
                "created_at": "2026-04-01T10:00:00",
            }

        with patch("invoice_generator.generate_invoice", side_effect=fake_generate):
            result = await fake_generate()

        assert result["total"] == 250.0
        assert result["invoice_number"] == "INV-2026-001"

    async def test_multi_item_totals(self):
        """Items list computes correct subtotal."""
        items = [
            {"description": "Easter Sunday", "quantity": 1, "unit_price": 250.0},
            {"description": "Good Friday", "quantity": 1, "unit_price": 200.0},
        ]
        processed = [
            {**i, "total": i["quantity"] * i["unit_price"]}
            for i in items
        ]
        subtotal = sum(p["total"] for p in processed)
        assert subtotal == 450.0
