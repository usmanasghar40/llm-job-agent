# Job agent with a human in the loop

[![tests](https://github.com/usmanasghar40/llm-job-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/usmanasghar40/llm-job-agent/actions/workflows/tests.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)

An agent that reads job offers, scores them with an LLM, picks a CV, drafts a cover letter and then
**waits**. Nothing is sent until you press Approve in Telegram. I built it for my own job search in
France.

```mermaid
flowchart LR
    F[France Travail API] --> D[De-duplicate]
    M[Job-alert emails<br/>read-only IMAP] --> D
    D --> B{Blocked<br/>contract type?}
    B -->|no| L[LLM: score, CV,<br/>letter, summary]
    L -->|score 55+| T[Telegram card]
    T -->|Approve| S[Send email, or hand you<br/>a ready-to-paste package]
    T -->|Skip| X[Discard]
```

## Design choices

- **Approval before action.** The only path to an outgoing email is a button press. Offers without
  an application address are handed back for you to submit; the agent never logs into job sites.
- **No scraping.** It uses the official France Travail API and the alert emails you already receive,
  read without marking them.
- **The model cannot invent a file.** A CV name that is not in the folder is replaced by a real one.
- **Bounded cost.** Blocked contract types are filtered before any model call, and each cycle has a
  cap on calls.
- **Structured output.** The model answers in JSON with a fixed shape.

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env                    # add your keys
cp profile.example.txt profile.txt      # describe yourself
cp searches.example.json searches.json  # what to search for
cp /path/to/your/*.pdf cv/
set -a; . ./.env; set +a
python -m bot.main
```

A `Dockerfile` and `fly.toml` are included for running it continuously on Fly.io.

## Tests

`pytest` checks the safety rules with fake Telegram, email and model calls: nothing is sent without
approval, a second tap sends nothing more, low scores stay hidden and an invented CV name is
rejected.

This is the public copy of a private repository: CVs, application history and personal settings
are not included.
