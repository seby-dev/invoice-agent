# Invoice Agent

A Telegram bot powered by Claude that generates professional PDF invoices through a natural language interface. Describe what you need in plain English — the AI handles the rest.

## Features

- **Conversational invoicing** — "Invoice Holy Cross for April Masses, 4 services at £240 each"
- **Multi-item invoices** — multiple line items per invoice in a single request
- **Client management** — add, edit, delete clients with full address and CC support
- **Invoice history** — sequential numbering (`INV-2026-001`), persistent JSON log, look up past invoices
- **Email delivery** — sends invoice PDF directly to the client with CC support
- **Duplicate invoices** — recreate a past invoice (useful for recurring monthly fees)
- **Professional PDF** — dark emerald theme, Cormorant Garamond typography

## Available Commands (Natural Language)

| Intent | Example message |
|---|---|
| Generate an invoice | "Invoice Holy Cross for Easter Sunday, 1 service at £250" |
| Multi-item invoice | "Invoice St Johns for organ (£250) and piano lesson (£60)" |
| Email the invoice | "Yes, send it" / "Email it to them" |
| List clients | "Show me my clients" |
| Add a client | "Add St Mary's Battersea, contact The Secretary, email sec@stmarys.com" |
| Edit a client | "Update Holy Cross email to new@holycross.com" |
| Delete a client | "Delete the test client" |
| List invoices | "Show my last 5 invoices" / "Invoices for Holy Cross" |
| Retrieve an invoice | "Get invoice INV-2026-003" |
| Resend an invoice | "Resend INV-2026-003 to the client" |
| Duplicate an invoice | "Create the same invoice as INV-2026-002" |

## Setup

### 1. Clone and create virtual environment

```bash
git clone <repo-url>
cd invoice-agent
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

### 2. Configure `.env`

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

| Variable | Description |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API key from console.anthropic.com |
| `TELEGRAM_BOT_TOKEN` | Token from @BotFather |
| `FROM_NAME` | Your name as it appears on invoices |
| `FROM_ADDRESS` | Your address (use `<br>` for line breaks) |
| `PAYMENT_ACCOUNT_NAME` | Bank account holder name |
| `PAYMENT_ACCOUNT_NUMBER` | Bank account number |
| `PAYMENT_SORT_CODE` | Sort code (format: `XX-XX-XX`) |
| `PAYMENT_NOTE` | Payment instructions text |
| `CURRENCY` | Currency symbol (default: `£`) |
| `SMTP_HOST` | SMTP server (default: `smtp.gmail.com`) |
| `SMTP_PORT` | SMTP port (default: `587`) |
| `SMTP_USER` | Gmail address |
| `SMTP_PASSWORD` | Gmail app-specific password |
| `FROM_EMAIL` | Sender email address |

### 3. Run the bot

```bash
python bot.py
```

## Project Structure

```
invoice-agent/
├── agent.py              # Claude agent — tool definitions and execution loop
├── bot.py                # Telegram bot entry point
├── invoice_generator.py  # PDF generation (Playwright + Jinja2) + client/invoice persistence
├── email_sender.py       # SMTP email delivery
├── clients.json          # Client database (auto-created)
├── invoices.json         # Invoice history (auto-created)
├── requirements.txt
├── templates/
│   ├── invoice.html      # PDF invoice template (dark emerald theme)
│   └── email.html        # Email body template
├── output/               # Generated PDFs (gitignored)
└── tests/
    ├── test_invoice_generator.py
    ├── test_email_sender.py
    └── test_agent.py
```

## Running Tests

```bash
pytest tests/ -v
```

## Invoice Numbering

Invoices are numbered sequentially per year: `INV-2026-001`, `INV-2026-002`, etc. The counter resets at the start of each calendar year. History is stored in `invoices.json`.

## Adding Gmail App Password

Gmail requires an [app-specific password](https://support.google.com/accounts/answer/185833) when 2FA is enabled:

1. Go to Google Account → Security → 2-Step Verification → App passwords
2. Generate a password for "Mail"
3. Use that 16-character password as `SMTP_PASSWORD` in `.env`
