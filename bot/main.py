"""Always-on orchestrator.

Thread A: every POLL_SECONDS, pull offers from all sources, dedupe, ask the model
          to score + pick CV + draft letter, push the good ones to Telegram.
          Also fires follow-up reminders and a weekly digest.
Main thread: long-poll Telegram for Approve / Skip button presses.
"""

import threading
import time
import traceback

from . import config, store, telegram
from .llm import evaluate
from .sources import francetravail, email_alerts
from . import followup, submit

STOP = threading.Event()


# states that mean "already handled, don't touch again"
_DONE = ("proposed", "approved", "applied", "skipped")


def _handle_offer(offer) -> bool:
    """Return True iff an LLM evaluation was actually attempted (counts toward
    the per-cycle budget). Offers stuck in 'error' or 'new' are retried."""
    row = store.get_offer(offer.key)
    if row and row["state"] in _DONE:
        return False
    if offer.blocked_by(config.BLOCKLIST):
        store.record_offer(offer, state="skipped")
        store.update_offer(offer.key, state="skipped")
        return False
    store.record_offer(offer, state="new")
    try:
        ev = evaluate(offer)
    except Exception as exc:  # noqa: BLE001
        print(f"[llm] FAILED for {offer.title!r}: {type(exc).__name__}: {exc}")
        store.update_offer(offer.key, state="error")
        return True
    print(f"[llm] {offer.source} {offer.title[:55]!r} -> score {ev['score']} "
          f"cv={ev.get('cv_file')}")
    if ev["score"] < config.MIN_FIT_SCORE:
        store.update_offer(offer.key, state="skipped", fit_score=ev["score"],
                           cv_file=ev.get("cv_file"))
        return True
    store.update_offer(offer.key, state="proposed", fit_score=ev["score"],
                       cv_file=ev["cv_file"], cover_letter=ev["cover_letter"])
    row = store.get_offer(offer.key)
    mid = telegram.send(telegram.offer_card(row, ev),
                        telegram.decision_buttons(offer.key))
    if mid:
        store.update_offer(offer.key, tg_message_id=mid)
    return True


def poll_cycle():
    n = 0
    for src in (francetravail.collect, email_alerts.collect):
        try:
            for offer in src():
                if n >= config.MAX_LLM_PER_CYCLE:
                    break
                if _handle_offer(offer):
                    n += 1
        except Exception as exc:  # noqa: BLE001
            print(f"[source] {src.__module__} failed: {exc}")
    return n


def worker():
    last_digest = float(store.kv_get("last_digest", 0) or 0)
    while not STOP.is_set():
        try:
            got = poll_cycle()
            print(f"[cycle] processed {got} new offer(s)")
            followup.run()
            if time.time() - last_digest > 7 * 86400:
                followup.weekly_digest()
                last_digest = time.time()
                store.kv_set("last_digest", last_digest)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        STOP.wait(config.POLL_SECONDS)


def handle_update(u: dict):
    cq = u.get("callback_query")
    if not cq:
        msg = (u.get("message") or {}).get("text", "")
        if msg.strip() in ("/stats", "/status"):
            s = store.stats()
            telegram.send(f"{s['last_7d']} in last 7d, {s['total']} total.")
        return
    data = cq.get("data", "")
    cid = cq["id"]
    action, _, key = data.partition(":")
    row = store.get_offer(key)
    if not row:
        telegram.answer_callback(cid, "expired")
        return
    if action == "no":
        store.update_offer(key, state="skipped")
        telegram.answer_callback(cid, "skipped")
        if row.get("tg_message_id"):
            telegram.edit(row["tg_message_id"],
                          f"⏭ skipped: {telegram.esc(row['title'])}", buttons=[])
        return
    if action == "ok":
        if row["state"] in ("applied", "approved"):
            telegram.answer_callback(cid, "already done")
            return
        store.update_offer(key, state="approved")
        telegram.answer_callback(cid, "working on it…")
        status = submit.approve(key)
        if row.get("tg_message_id"):
            telegram.edit(row["tg_message_id"],
                          f"✅ {telegram.esc(row['title'])} — {status}", buttons=[])


def main():
    store.init()
    telegram.send("🤖 Assisted job-apply bot online. "
                  f"Polling {len(config.SEARCHES)} FT searches"
                  + (", + email alerts" if config.EMAIL_INGEST_ENABLED else "")
                  + f". Sending is {'ON' if config.SEND_ENABLED else 'OFF (manual only)'}.")
    threading.Thread(target=worker, daemon=True).start()

    offset = int(store.kv_get("tg_offset", 0) or 0)
    while not STOP.is_set():
        try:
            for u in telegram.get_updates(offset + 1):
                offset = u["update_id"]
                store.kv_set("tg_offset", offset)
                handle_update(u)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        STOP.set()
