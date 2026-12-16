"""Thin Telegram Bot API wrapper (long polling, inline keyboards)."""

import html
import json
import urllib.parse

import requests

from . import config

API = f"https://api.telegram.org/bot{config.TG_TOKEN}"


def _post(method: str, payload: dict) -> dict:
    r = requests.post(f"{API}/{method}", json=payload, timeout=40)
    j = r.json()
    if not j.get("ok"):
        print(f"[telegram] {method} error: {j}")
    return j


def send(text: str, buttons=None, chat_id=None) -> int | None:
    payload = {
        "chat_id": chat_id or config.TG_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    j = _post("sendMessage", payload)
    return j.get("result", {}).get("message_id")


def edit(message_id: int, text: str, buttons=None):
    payload = {
        "chat_id": config.TG_CHAT_ID,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }
    if buttons is not None:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    _post("editMessageText", payload)


def answer_callback(callback_id: str, text: str = ""):
    _post("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})


def get_updates(offset: int, timeout: int = 25):
    r = requests.get(
        f"{API}/getUpdates",
        params={"offset": offset, "timeout": timeout,
                "allowed_updates": json.dumps(["callback_query", "message"])},
        timeout=timeout + 10,
    )
    return r.json().get("result", [])


def esc(s: str) -> str:
    return html.escape(s or "")


def maps_link(company: str, location: str) -> str:
    q = " ".join(
        x for x in (company, location)
        if x and x.lower() not in ("entreprise non precisee", "")
    ) or location or ""
    if not q:
        return ""
    url = ("https://www.google.com/maps/search/?api=1&query="
           + urllib.parse.quote(q))
    return f'\U0001f4cd <a href="{url}">View location on Google Maps</a>'


def offer_card(offer_row: dict, ev: dict) -> str:
    o = json.loads(offer_row["payload"])
    lines = [
        f"<b>{esc(o['title'])}</b>  ·  fit {ev['score']}/100",
        esc(o["company"] or o["source"]),
    ]
    meta = " · ".join(x for x in (o["location"], o["contract"], o["salary"]) if x)
    if meta:
        lines.append(esc(meta))
    if ev.get("summary"):
        lines.append(f"\n\U0001f4dd {esc(ev['summary'])}")
    lines.append(f"\n<i>{esc(ev['reason'])}</i>")
    lines.append(f"CV: <code>{esc(ev['cv_file'])}</code>")
    lines.append(f"\n{esc(o['url'])}")
    ml = maps_link(o.get("company", ""), o.get("location", ""))
    if ml:
        lines.append(ml)
    lines.append("\n— draft cover letter —\n" + esc(ev["cover_letter"]))
    if o.get("apply_email"):
        lines.append(f"\n✉️ Approve = send email to {esc(o['apply_email'])}")
    else:
        lines.append("\n↗️ Approve = open the posting pre-filled; you click submit")
    return "\n".join(lines)


def decision_buttons(key: str):
    return [[
        {"text": "✅ Approve", "callback_data": f"ok:{key}"},
        {"text": "⏭ Skip", "callback_data": f"no:{key}"},
    ]]
