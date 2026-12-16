"""OpenAI: score fit, pick the best CV, draft a cover letter."""

import json

from openai import OpenAI

from . import config, cv

_client = OpenAI(api_key=config.OPENAI_API_KEY)

INSTRUCTIONS = """You help a job seeker apply efficiently.

For each job you receive:
1. Score 0-100 how worth applying it is for this person right now (fit +
   realism + value). Roles matching the profile -> high. Roles the profile says
   are impossible, or that need experience the person lacks -> low.
2. Choose exactly one CV filename from the catalogue that best fits.
3. Write a cover letter (French if the posting is French, else English),
   120-180 words, specific to the role, first person, no invented facts, no
   placeholders like [X]. Sign as the applicant's name.
4. Give a one-line reason for the score.
5. Write a 1-2 sentence plain-English summary of the job: what the work is,
   contract type, hours, pay if stated, and location. Always in English even
   when the posting is French.

Respond with a JSON object of exactly this shape:
{"score": int, "cv_file": string, "language": "fr"|"en",
 "cover_letter": string, "reason": string, "summary": string}
"""

SYSTEM = f"{INSTRUCTIONS}\nProfile of the applicant:\n{config.PROFILE}\n"


def evaluate(offer) -> dict:
    prompt = f"""CV CATALOGUE:
{cv.summary_block()}

JOB POSTING:
source: {offer.source}
title: {offer.title}
company: {offer.company}
location: {offer.location}
contract: {offer.contract}
salary: {offer.salary}
url: {offer.url}
description:
{offer.description[:4000]}

Applicant name: {config.APPLICANT_NAME}
Applicant email: {config.APPLICANT_EMAIL}
Applicant phone: {config.APPLICANT_PHONE}
"""
    resp = _client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
        max_tokens=1200,
        temperature=0.4,
    )
    data = json.loads(resp.choices[0].message.content)

    # guard: make sure the chosen CV actually exists, else fall back
    cats = list(cv.catalog().keys())
    if data.get("cv_file") not in cats and cats:
        data["cv_file"] = cats[0]
    data["score"] = int(data.get("score", 0))
    data.setdefault("reason", "")
    data.setdefault("cover_letter", "")
    data.setdefault("summary", "")
    return data
