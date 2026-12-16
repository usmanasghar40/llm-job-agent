"""On Approve: send the application email (if we have an address) or hand back
a ready-to-paste package for a manual one-click submit."""

import json
import smtplib
import ssl
from email.message import EmailMessage

from . import config, cv, store, telegram


def _send_email(to_addr: str, subject: str, body: str, cv_file: str) -> None:
    msg = EmailMessage()
    msg["From"] = f"{config.APPLICANT_NAME} <{config.SMTP_USER}>"
    msg["To"] = to_addr
    msg["Subject"] = subject
    if config.APPLICANT_EMAIL and config.APPLICANT_EMAIL != config.SMTP_USER:
        msg["Reply-To"] = config.APPLICANT_EMAIL
    msg.set_content(body)

    path = cv.path_for(cv_file)
    if path:
        msg.add_attachment(
            path.read_bytes(),
            maintype="application",
            subtype="pdf",
            filename=path.name,
        )
    ctx = ssl.create_default_context()
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as s:
        s.starttls(context=ctx)
        s.login(config.SMTP_USER, config.SMTP_PASS)
        s.send_message(msg)


def approve(key: str) -> str:
    """Returns a short status string for the Telegram callback toast."""
    row = store.get_offer(key)
    if not row:
        return "offer not found"
    o = json.loads(row["payload"])
    cv_file = row["cv_file"] or ""
    letter = row["cover_letter"] or ""
    lang = "fr" if any(c in letter.lower() for c in ("madame", "monsieur", "cordialement")) else "en"

    if o.get("apply_email") and config.SEND_ENABLED:
        subject = (f"Candidature – {o['title']}" if lang == "fr"
                   else f"Application – {o['title']}")
        try:
            _send_email(o["apply_email"], subject, letter, cv_file)
        except Exception as exc:  # noqa: BLE001
            store.update_offer(key, state="error")
            return f"email failed: {exc}"
        store.update_offer(key, state="applied")
        store.record_application(row, cv_file, method="email")
        telegram.send(
            f"✅ <b>Sent</b> to {telegram.esc(o['apply_email'])}\n"
            f"{telegram.esc(o['title'])} — {telegram.esc(o['company'])}\n"
            f"CV: <code>{telegram.esc(cv_file)}</code>\n"
            f"Follow-up reminder in {config.FOLLOWUP_DAYS} days."
        )
        return "email sent"

    # manual channel: give a paste-ready package
    store.update_offer(key, state="applied")
    store.record_application(row, cv_file, method="manual")
    ml = telegram.maps_link(o.get("company", ""), o.get("location", ""))
    telegram.send(
        "📋 <b>Ready to submit</b> (paste + click submit yourself):\n"
        f"{telegram.esc(o['title'])} — {telegram.esc(o['company'] or o['source'])}\n"
        f"{telegram.esc(o['url'])}\n"
        + (ml + "\n" if ml else "")
        + f"CV to upload: <code>{telegram.esc(cv_file)}</code>\n\n"
        "— cover letter —\n" + telegram.esc(letter)
    )
    return "prepared for manual submit"
