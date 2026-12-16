"""Ingest job-alert emails (LinkedIn, Indeed, Welcome to the Jungle, APEC,
HelloWork, ...) from an IMAP mailbox and turn the links into Offers.

READ-ONLY: the mailbox is opened `readonly=True` and messages are fetched with
BODY.PEEK[], so nothing is ever marked as read or modified. Progress is tracked
by a high-water-mark IMAP UID stored in our own database.

You keep the sites' own saved-search alerts turned on and pointed at this
mailbox (or a Gmail label). Nothing is scraped behind a login.
"""

import email
import imaplib
import re
from email.header import decode_header
from html.parser import HTMLParser

from .. import config, store
from ..models import Offer, id_from_url

SENDER_SOURCE = [
    ("linkedin.com", "linkedin"),
    ("indeed.com", "indeed"),
    ("welcometothejungle.com", "wttj"),
    ("wttj.co", "wttj"),
    ("apec.fr", "apec"),
    ("hellowork.com", "hellowork"),
]

# Links that are jobs, not tracking/unsubscribe junk.
JOB_URL_HINTS = re.compile(
    r"(indeed\.com/(rc|viewjob|job|pagead)|"
    r"linkedin\.com/(jobs|comm/jobs)/view|"
    r"welcometothejungle\.com/[a-z]{2}/companies/[^/]+/jobs/|"
    r"apec\.fr/candidat/recherche-emploi.*offre|"
    r"hellowork\.com/[^ ]*/emploi/)",
    re.I,
)


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []
        self._in_a = False
        self._href = None
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._in_a = True
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._in_a:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._in_a:
            if self._href:
                self.hrefs.append((self._href, " ".join(self._text).strip()))
            self._in_a = False
            self._href = None


def _decode(s) -> str:
    if not s:
        return ""
    return "".join(
        (b.decode(enc or "utf-8", "ignore") if isinstance(b, bytes) else b)
        for b, enc in decode_header(s)
    )


def _source_for(from_addr: str) -> str | None:
    a = (from_addr or "").lower()
    for needle, src in SENDER_SOURCE:
        if needle in a:
            return src
    return None


def _bodies(msg):
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() in ("text/html", "text/plain"):
                try:
                    yield (part.get_content_type(),
                           part.get_payload(decode=True).decode(
                               part.get_content_charset() or "utf-8", "ignore"))
                except Exception:  # noqa: BLE001
                    continue
    else:
        try:
            yield (msg.get_content_type(),
                   msg.get_payload(decode=True).decode(
                       msg.get_content_charset() or "utf-8", "ignore"))
        except Exception:  # noqa: BLE001
            return


def _clean_url(u: str) -> str:
    u = re.sub(r"[?&](utm_[^=]+|refId|trackingId|trk|eBP|lipi|src|from)=[^&]*", "", u)
    return u.split("#")[0].rstrip("?&")


def _offers_from_message(msg, src: str):
    subject = _decode(msg.get("Subject"))
    found = []
    for ctype, body in _bodies(msg):
        if ctype == "text/html":
            p = _Links()
            try:
                p.feed(body)
            except Exception:  # noqa: BLE001
                pass
            candidates = p.hrefs
        else:
            candidates = [(m.group(0), "") for m in re.finditer(r"https?://\S+", body)]
        for href, text in candidates:
            if not href or not JOB_URL_HINTS.search(href):
                continue
            url = _clean_url(href)
            found.append(Offer(
                source=src,
                external_id=id_from_url(url),
                title=(text or subject)[:160],
                description=f"From {src} job alert — subject: {subject}",
                url=url,
            ))
    return list({o.url: o for o in found}.values())


def collect():
    if not config.EMAIL_INGEST_ENABLED:
        return
    try:
        M = imaplib.IMAP4_SSL(config.IMAP_HOST)
        M.login(config.IMAP_USER, config.IMAP_PASS)
        M.select(config.IMAP_FOLDER, readonly=True)   # never modifies the mailbox
    except Exception as exc:  # noqa: BLE001
        print(f"[email] IMAP connect failed: {exc}")
        return

    try:
        last_uid = int(store.kv_get("imap_last_uid", 0) or 0)
        typ, data = M.uid("search", None, f"UID {last_uid + 1}:*")
        if typ != "OK" or not data or not data[0]:
            return
        uids = [int(x) for x in data[0].split() if int(x) > last_uid]
        if not uids:
            return

        # First ever run: don't replay the whole mailbox — just set the mark.
        if last_uid == 0:
            store.kv_set("imap_last_uid", max(uids))
            print(f"[email] baseline: high-water UID set to {max(uids)}, no replay")
            return

        for uid in sorted(uids):
            typ, raw = M.uid("fetch", str(uid), "(BODY.PEEK[])")  # PEEK = no \Seen
            if typ == "OK" and raw and raw[0]:
                msg = email.message_from_bytes(raw[0][1])
                src = _source_for(_decode(msg.get("From")))
                if src:  # only touch mail we recognise as a job alert
                    for offer in _offers_from_message(msg, src):
                        yield offer
            store.kv_set("imap_last_uid", uid)
    finally:
        try:
            M.logout()
        except Exception:  # noqa: BLE001
            pass
