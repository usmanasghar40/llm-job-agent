"""Nudge you to follow up on applications that have gone quiet."""

from . import store, telegram


def run():
    due = store.due_followups()
    for app in due:
        telegram.send(
            "⏰ <b>Follow up</b>\n"
            f"{telegram.esc(app['title'])} — {telegram.esc(app['company'])}\n"
            f"Applied {int((__import__('time').time() - app['applied_at']) // 86400)} days ago "
            f"via {app['method']}.\n"
            f"{telegram.esc(app['url'])}\n"
            "A short 'still interested, happy to answer questions' email helps."
        )
        store.mark_followed_up(app["key"])


def weekly_digest():
    s = store.stats()
    telegram.send(
        f"📊 <b>Weekly</b>: {s['last_7d']} applications in the last 7 days, "
        f"{s['total']} total."
    )
