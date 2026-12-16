"""Assisted job-application bot.

Pipeline: collect offers (France Travail API + job-alert emails) -> dedupe ->
for each new offer ask an LLM to score fit, pick the best-matching CV and draft
a cover letter -> push to Telegram with Approve and Skip buttons.

Nothing is submitted automatically. On Approve:
  * offers with an application email   -> the email is sent (CV attached)
  * everything else (LinkedIn/Indeed/company sites) -> you get the link and the
    tailored letter to paste, and submit the final step yourself.
"""
