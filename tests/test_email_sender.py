"""Tests for email_sender.py — error handling, SMTP success and failure paths."""
from __future__ import annotations

import smtplib
from pathlib import Path
from unittest.mock import MagicMock, mock_open, patch

import pytest

import email_sender


SAMPLE_INVOICE = {
    "client_name": "Test Church",
    "client_email": "church@test.com",
    "client_cc": [],
    "invoice_number": "INV-2026-001",
    "date": "1 April 2026",
    "items": [{"description": "Easter Sunday", "quantity": 1, "unit_price": 250.0, "total": 250.0}],
    "total": 250.0,
    "currency": "£",
    "pdf_path": "/tmp/fake-invoice.pdf",
}


def _mock_smtp_context():
    """Return a context-manager-compatible mock SMTP server."""
    mock_server = MagicMock()
    mock_smtp = MagicMock()
    mock_smtp.__enter__ = MagicMock(return_value=mock_server)
    mock_smtp.__exit__ = MagicMock(return_value=False)
    return mock_smtp, mock_server


def _mock_jinja_env():
    """Return a Jinja2 Environment mock whose template.render() returns a plain HTML string."""
    mock_tmpl = MagicMock()
    mock_tmpl.render.return_value = "<html><body>Mock email body</body></html>"
    mock_env = MagicMock()
    mock_env.get_template.return_value = mock_tmpl
    return mock_env


class TestSendInvoiceEmailSuccess:
    def test_returns_success_dict(self):
        mock_smtp, _ = _mock_smtp_context()
        with patch("email_sender.Environment", return_value=_mock_jinja_env()), \
             patch("smtplib.SMTP", return_value=mock_smtp), \
             patch("builtins.open", mock_open(read_data=b"%PDF-1.4")):
            result = email_sender.send_invoice_email(SAMPLE_INVOICE)
        assert result == {"success": True}

    def test_calls_sendmail_with_correct_recipients(self):
        mock_smtp, mock_server = _mock_smtp_context()
        with patch("email_sender.Environment", return_value=_mock_jinja_env()), \
             patch("smtplib.SMTP", return_value=mock_smtp), \
             patch("builtins.open", mock_open(read_data=b"%PDF-1.4")):
            email_sender.send_invoice_email(SAMPLE_INVOICE)
        mock_server.sendmail.assert_called_once()
        call_args = mock_server.sendmail.call_args
        assert "church@test.com" in call_args[0][1]

    def test_cc_recipients_included(self):
        invoice = {**SAMPLE_INVOICE, "client_cc": ["cc@test.com"]}
        mock_smtp, mock_server = _mock_smtp_context()
        with patch("email_sender.Environment", return_value=_mock_jinja_env()), \
             patch("smtplib.SMTP", return_value=mock_smtp), \
             patch("builtins.open", mock_open(read_data=b"%PDF-1.4")):
            result = email_sender.send_invoice_email(invoice)
        assert result["success"] is True
        call_args = mock_server.sendmail.call_args
        recipients = call_args[0][1]
        assert "cc@test.com" in recipients


class TestSendInvoiceEmailMissingEmail:
    def test_returns_error_when_no_client_email(self):
        invoice = {**SAMPLE_INVOICE, "client_email": ""}
        result = email_sender.send_invoice_email(invoice)
        assert result["success"] is False
        assert "email" in result["error"].lower()

    def test_returns_error_when_email_key_missing(self):
        invoice = {k: v for k, v in SAMPLE_INVOICE.items() if k != "client_email"}
        result = email_sender.send_invoice_email(invoice)
        assert result["success"] is False


class TestSendInvoiceEmailSmtpFailures:
    def test_auth_error_returns_friendly_message(self):
        mock_smtp, mock_server = _mock_smtp_context()
        mock_server.login.side_effect = smtplib.SMTPAuthenticationError(535, b"Auth failed")
        with patch("email_sender.Environment", return_value=_mock_jinja_env()), \
             patch("smtplib.SMTP", return_value=mock_smtp), \
             patch("builtins.open", mock_open(read_data=b"%PDF-1.4")):
            result = email_sender.send_invoice_email(SAMPLE_INVOICE)
        assert result["success"] is False
        assert "authentication" in result["error"].lower()

    def test_smtp_exception_returns_error(self):
        mock_smtp, mock_server = _mock_smtp_context()
        mock_server.sendmail.side_effect = smtplib.SMTPException("Connection refused")
        with patch("email_sender.Environment", return_value=_mock_jinja_env()), \
             patch("smtplib.SMTP", return_value=mock_smtp), \
             patch("builtins.open", mock_open(read_data=b"%PDF-1.4")):
            result = email_sender.send_invoice_email(SAMPLE_INVOICE)
        assert result["success"] is False

    def test_missing_pdf_returns_error(self):
        with patch("builtins.open", side_effect=FileNotFoundError("No such file")):
            result = email_sender.send_invoice_email(SAMPLE_INVOICE)
        assert result["success"] is False
        assert "not found" in result["error"].lower()

    def test_never_raises(self):
        """send_invoice_email must never propagate an exception."""
        with patch("smtplib.SMTP", side_effect=Exception("Unexpected crash")):
            result = email_sender.send_invoice_email(SAMPLE_INVOICE)
        assert result["success"] is False
        assert "error" in result
