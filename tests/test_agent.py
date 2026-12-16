"""The safety rules of the agent, checked without network access."""
import json
from types import SimpleNamespace

import pytest

from bot import config, cv, llm, main, store, submit, telegram
from bot.models import Offer


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    """A clean database, no Telegram traffic and no real email."""
    config.DB_PATH.unlink(missing_ok=True)
    store.init()
    sent = SimpleNamespace(messages=[], emails=[])
    monkeypatch.setattr(telegram, "send", lambda text, *a, **k: sent.messages.append(text) or len(sent.messages))
    monkeypatch.setattr(telegram, "edit", lambda *a, **k: None)
    monkeypatch.setattr(telegram, "answer_callback", lambda *a, **k: None)
    monkeypatch.setattr(submit, "_send_email", lambda *a: sent.emails.append(a))
    return sent


def offer(**extra):
    return Offer(source="test", external_id="1", title="NLP engineer", company="Acme", **extra)


def verdict(**extra):
    return {"score": 90, "cv_file": "cv-nlp.pdf", "cover_letter": "Dear team", "reason": "fit", "summary": "", **extra}


def button(action, key):
    return {"callback_query": {"id": "1", "data": f"{action}:{key}"}}


def test_a_good_offer_waits_for_approval(monkeypatch, fakes):
    monkeypatch.setattr(main, "evaluate", lambda o: verdict())
    job = offer(apply_email="jobs@acme.example")
    main._handle_offer(job)

    assert store.get_offer(job.key)["state"] == "proposed"
    assert len(fakes.messages) == 1
    assert fakes.emails == []

    main.handle_update(button("ok", job.key))
    assert len(fakes.emails) == 1
    main.handle_update(button("ok", job.key))  # a second tap sends nothing more
    assert len(fakes.emails) == 1


def test_skip_never_sends(monkeypatch, fakes):
    monkeypatch.setattr(main, "evaluate", lambda o: verdict())
    job = offer(apply_email="jobs@acme.example")
    main._handle_offer(job)
    main.handle_update(button("no", job.key))

    assert store.get_offer(job.key)["state"] == "skipped"
    assert fakes.emails == []


def test_without_an_application_address_you_submit_it_yourself(monkeypatch, fakes):
    monkeypatch.setattr(main, "evaluate", lambda o: verdict())
    job = offer(url="https://jobs.example/1")
    main._handle_offer(job)
    main.handle_update(button("ok", job.key))

    assert fakes.emails == []
    assert "click submit yourself" in fakes.messages[-1]


def test_low_scores_are_not_shown(monkeypatch, fakes):
    monkeypatch.setattr(main, "evaluate", lambda o: verdict(score=10))
    job = offer()
    main._handle_offer(job)

    assert store.get_offer(job.key)["state"] == "skipped"
    assert fakes.messages == []


def test_blocked_contract_types_cost_no_model_call(monkeypatch, fakes):
    monkeypatch.setattr(main, "evaluate", lambda o: pytest.fail("the model was called"))
    assert main._handle_offer(offer(contract="freelance")) is False


def test_an_invented_cv_name_is_replaced_by_a_real_one(monkeypatch):
    reply = json.dumps(verdict(cv_file="made-up.pdf"))
    completion = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])
    monkeypatch.setattr(llm._client.chat.completions, "create", lambda **kwargs: completion)
    monkeypatch.setattr(cv, "catalog", lambda: {"cv-nlp.pdf": "NLP", "cv-data.pdf": "data"})

    assert llm.evaluate(offer())["cv_file"] == "cv-nlp.pdf"
