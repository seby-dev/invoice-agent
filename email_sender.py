from __future__ import annotations

import os
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

logger = logging.getLogger(__name__)
TEMPLATES_DIR = Path(__file__).parent / "templates"


def send_invoice_email(invoice_data: dict) -> dict:
    """Send the invoice PDF to the client via email.

    Returns a dict: {"success": True} or {"success": False, "error": "..."}.
    Never raises — all failures are captured and returned as error dicts.
    """
    try:
        smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_user = os.getenv("SMTP_USER", "")
        smtp_password = os.getenv("SMTP_PASSWORD", "")
        from_email = os.getenv("FROM_EMAIL", smtp_user)
        from_name = os.getenv("FROM_NAME", "")

        to_email = invoice_data.get("client_email", "")
        if not to_email:
            return {"success": False, "error": "Client has no email address on file."}

        env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))
        template = env.get_template("email.html")

        html_body = template.render(
            from_name=from_name,
            from_email=from_email,
            client_name=invoice_data["client_name"],
            invoice_number=invoice_data["invoice_number"],
            date=invoice_data["date"],
            items=invoice_data.get("items", []),
            total=invoice_data["total"],
            currency=invoice_data["currency"],
            payment_note=os.getenv("PAYMENT_NOTE", ""),
        )

        cc_list = invoice_data.get("client_cc", [])

        msg = MIMEMultipart()
        msg["From"] = f"{from_name} <{from_email}>"
        msg["To"] = to_email
        if cc_list:
            msg["Cc"] = ", ".join(cc_list)
        msg["Subject"] = f"Invoice {invoice_data['invoice_number']} — {from_name}"

        msg.attach(MIMEText(html_body, "html"))

        pdf_path = invoice_data["pdf_path"]
        with open(pdf_path, "rb") as f:
            attachment = MIMEApplication(f.read(), _subtype="pdf")
            attachment.add_header(
                "Content-Disposition", "attachment", filename=Path(pdf_path).name
            )
            msg.attach(attachment)

        all_recipients = [to_email] + cc_list

        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.sendmail(from_email, all_recipients, msg.as_string())

        logger.info(f"Invoice {invoice_data['invoice_number']} emailed to {to_email}")
        return {"success": True}

    except FileNotFoundError as e:
        logger.error(f"PDF not found for emailing: {e}")
        return {"success": False, "error": f"Invoice PDF file not found: {e}"}
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP authentication failed — check SMTP_USER and SMTP_PASSWORD in .env")
        return {"success": False, "error": "Email authentication failed. Check your SMTP credentials in .env."}
    except smtplib.SMTPException as e:
        logger.error(f"SMTP error: {e}")
        return {"success": False, "error": f"Email delivery failed: {e}"}
    except Exception as e:
        logger.error(f"Unexpected error sending email: {e}")
        return {"success": False, "error": str(e)}
