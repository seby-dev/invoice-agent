"""Tests for agent.py — tool execution logic (no Claude API calls)."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import agent
import invoice_generator as ig


# ── Fixtures ──────────────────────────────────────────────────────────────────

CHAT_ID = 12345

SAMPLE_INVOICE = {
    "pdf_path": "/tmp/invoice.pdf",
    "client_key": "holy-cross",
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


@pytest.fixture(autouse=True)
def isolated_files(tmp_path, monkeypatch):
    monkeypatch.setattr(ig, "CLIENTS_FILE", tmp_path / "clients.json")
    monkeypatch.setattr(ig, "INVOICES_FILE", tmp_path / "invoices.json")
    monkeypatch.setattr(ig, "OUTPUT_DIR", tmp_path / "output")
    # Clear in-memory agent state between tests
    agent._histories.clear()
    agent._last_invoice.clear()


# ── Client tools ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestListClientstool:
    async def test_empty_returns_message(self):
        result = json.loads(await agent._execute_tool("list_clients", {}, CHAT_ID))
        assert "No clients" in result["result"]

    async def test_returns_saved_clients(self):
        ig.add_client("holy-cross", "Test Church", "London", "e@test.com")
        result = json.loads(await agent._execute_tool("list_clients", {}, CHAT_ID))
        assert "holy-cross" in result


@pytest.mark.asyncio
class TestGetClientTool:
    async def test_returns_client_data(self):
        ig.add_client("holy-cross", "Test Church", "London", "e@test.com")
        result = json.loads(await agent._execute_tool("get_client", {"client_key": "holy-cross"}, CHAT_ID))
        assert "holy-cross" in result

    async def test_unknown_key_returns_error(self):
        result = json.loads(await agent._execute_tool("get_client", {"client_key": "unknown"}, CHAT_ID))
        assert "error" in result


@pytest.mark.asyncio
class TestAddClientTool:
    async def test_adds_client(self):
        await agent._execute_tool("add_client", {
            "key": "new-church", "name": "New Church", "address": "1 Lane"
        }, CHAT_ID)
        assert "new-church" in ig.load_clients()


@pytest.mark.asyncio
class TestEditClientTool:
    async def test_edits_client_name(self):
        ig.add_client("church", "Old Name", "Addr", "e@test.com")
        result = json.loads(await agent._execute_tool("edit_client", {
            "key": "church", "name": "New Name"
        }, CHAT_ID))
        assert "updated" in result["result"]
        assert ig.load_clients()["church"]["name"] == "New Name"

    async def test_unknown_key_returns_error(self):
        result = json.loads(await agent._execute_tool("edit_client", {
            "key": "nonexistent", "name": "X"
        }, CHAT_ID))
        assert "error" in result


@pytest.mark.asyncio
class TestDeleteClientTool:
    async def test_deletes_client(self):
        ig.add_client("church", "Name", "Addr", "e@test.com")
        result = json.loads(await agent._execute_tool("delete_client", {"key": "church"}, CHAT_ID))
        assert "deleted" in result["result"]
        assert "church" not in ig.load_clients()

    async def test_unknown_key_returns_error(self):
        result = json.loads(await agent._execute_tool("delete_client", {"key": "nonexistent"}, CHAT_ID))
        assert "error" in result


# ── Invoice generation tools ──────────────────────────────────────────────────

@pytest.mark.asyncio
class TestGenerateInvoiceTool:
    async def test_calls_generate_invoice_and_caches(self):
        with patch("agent.generate_invoice", new_callable=AsyncMock, return_value=SAMPLE_INVOICE):
            result = json.loads(await agent._execute_tool("generate_invoice", {
                "client_key": "holy-cross",
                "items": [{"description": "Mass", "quantity": 1, "unit_price": 250.0}],
            }, CHAT_ID))
        assert result["invoice_number"] == "INV-2026-001"
        assert agent._last_invoice[CHAT_ID] == SAMPLE_INVOICE

    async def test_generation_error_propagates(self):
        with patch("agent.generate_invoice", side_effect=ValueError("Client not found")):
            result = json.loads(await agent._execute_tool("generate_invoice", {
                "client_key": "missing",
                "items": [{"description": "X", "quantity": 1, "unit_price": 100}],
            }, CHAT_ID))
        assert "error" in result


@pytest.mark.asyncio
class TestDuplicateInvoiceTool:
    async def test_duplicates_from_history(self):
        ig.save_invoice(SAMPLE_INVOICE)
        with patch("agent.generate_invoice", new_callable=AsyncMock, return_value={
            **SAMPLE_INVOICE, "invoice_number": "INV-2026-002"
        }):
            result = json.loads(await agent._execute_tool("duplicate_invoice", {
                "invoice_number": "INV-2026-001"
            }, CHAT_ID))
        assert result["invoice_number"] == "INV-2026-002"
        assert "INV-2026-001" in result["result"]

    async def test_unknown_invoice_returns_error(self):
        result = json.loads(await agent._execute_tool("duplicate_invoice", {
            "invoice_number": "INV-2026-999"
        }, CHAT_ID))
        assert "error" in result


# ── Email tools ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestSendInvoiceEmailTool:
    async def test_no_last_invoice_returns_error(self):
        result = json.loads(await agent._execute_tool("send_invoice_email", {}, CHAT_ID))
        assert "error" in result

    async def test_success_marks_emailed(self):
        agent._last_invoice[CHAT_ID] = SAMPLE_INVOICE
        ig.save_invoice(SAMPLE_INVOICE)
        with patch("agent.send_invoice_email", return_value={"success": True}):
            result = json.loads(await agent._execute_tool("send_invoice_email", {}, CHAT_ID))
        assert "emailed" in result["result"]
        assert ig.load_invoices()["INV-2026-001"]["emailed"] is True

    async def test_smtp_failure_returns_error(self):
        agent._last_invoice[CHAT_ID] = SAMPLE_INVOICE
        with patch("agent.send_invoice_email", return_value={"success": False, "error": "Auth failed"}):
            result = json.loads(await agent._execute_tool("send_invoice_email", {}, CHAT_ID))
        assert "error" in result
        assert "Auth failed" in result["error"]


@pytest.mark.asyncio
class TestResendInvoiceTool:
    async def test_resends_from_history(self):
        ig.save_invoice(SAMPLE_INVOICE)
        with patch("agent.send_invoice_email", return_value={"success": True}):
            result = json.loads(await agent._execute_tool("resend_invoice", {
                "invoice_number": "INV-2026-001"
            }, CHAT_ID))
        assert "re-sent" in result["result"]

    async def test_unknown_invoice_returns_error(self):
        result = json.loads(await agent._execute_tool("resend_invoice", {
            "invoice_number": "INV-2026-999"
        }, CHAT_ID))
        assert "error" in result


# ── History tools ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestListInvoicesTool:
    async def test_empty_returns_message(self):
        result = json.loads(await agent._execute_tool("list_invoices", {}, CHAT_ID))
        assert "No invoices" in result["result"]

    async def test_returns_invoice_summaries(self):
        ig.save_invoice(SAMPLE_INVOICE)
        result = json.loads(await agent._execute_tool("list_invoices", {}, CHAT_ID))
        assert isinstance(result, list)
        assert result[0]["invoice_number"] == "INV-2026-001"

    async def test_filters_by_client_key(self):
        ig.save_invoice(SAMPLE_INVOICE)
        ig.save_invoice({**SAMPLE_INVOICE, "invoice_number": "INV-2026-002", "client_key": "other"})
        result = json.loads(await agent._execute_tool("list_invoices", {
            "client_key": "holy-cross"
        }, CHAT_ID))
        assert all(r["invoice_number"] == "INV-2026-001" for r in result)

    async def test_limit_is_respected(self):
        for i in range(1, 6):
            ig.save_invoice({**SAMPLE_INVOICE, "invoice_number": f"INV-2026-{i:03d}"})
        result = json.loads(await agent._execute_tool("list_invoices", {"limit": 3}, CHAT_ID))
        assert len(result) == 3


@pytest.mark.asyncio
class TestGetInvoiceTool:
    async def test_returns_invoice_and_caches(self):
        ig.save_invoice(SAMPLE_INVOICE)
        result = json.loads(await agent._execute_tool("get_invoice", {
            "invoice_number": "INV-2026-001"
        }, CHAT_ID))
        assert result["invoice_number"] == "INV-2026-001"
        assert agent._last_invoice[CHAT_ID]["invoice_number"] == "INV-2026-001"

    async def test_unknown_invoice_returns_error(self):
        result = json.loads(await agent._execute_tool("get_invoice", {
            "invoice_number": "INV-2026-999"
        }, CHAT_ID))
        assert "error" in result


# ── Conversation management ───────────────────────────────────────────────────

class TestResetConversation:
    def test_clears_history_and_cache(self):
        agent._histories[CHAT_ID] = [{"role": "user", "content": "hello"}]
        agent._last_invoice[CHAT_ID] = SAMPLE_INVOICE
        agent.reset_conversation(CHAT_ID)
        assert CHAT_ID not in agent._histories
        assert CHAT_ID not in agent._last_invoice

    def test_no_error_when_nothing_to_clear(self):
        agent.reset_conversation(99999)  # should not raise
