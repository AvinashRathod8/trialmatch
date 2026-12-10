"""OpenAI calls: (1) extract a patient profile from free text, (2) score trial eligibility."""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).parent / ".env")
MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")
PREGNANCY = re.compile(r"pregnan|breast-?\s?feeding|lactating", re.I)
BATCH = 8  # trials per scoring call; batches run in parallel


@lru_cache
def _client() -> OpenAI:
    # reads OPENAI_API_KEY; short timeout so a dead connection reaches the saved demo quickly
    return OpenAI(timeout=45, max_retries=1)


PROFILE_SCHEMA = {
    "type": "object",
    "properties": {
        "condition": {"type": "string", "description": "Primary condition, standard medical term"},
        "broad_condition": {"type": "string", "description":
                            "The general disease without subtype, e.g. 'breast cancer'"},
        "search_terms": {"type": "array", "items": {"type": "string"}, "description":
                         "2-5 short phrases trial listings use for this patient's stage or "
                         "treatment setting, e.g. 'early stage', 'stage II', 'adjuvant'. "
                         "Empty if no stage or setting is given."},
        "age": {"type": ["integer", "null"]},
        "sex": {"type": "string", "enum": ["MALE", "FEMALE", "UNKNOWN"]},
        "location": {"type": ["string", "null"], "description": "City or country"},
        "lat": {"type": ["number", "null"], "description":
                "Approximate latitude of the city; null if no city or region is named"},
        "lon": {"type": ["number", "null"], "description": "Approximate longitude, same rule"},
        "key_facts": {"type": "array", "items": {"type": "string"},
                      "description": "Stage, prior treatments, comorbidities, meds, lab values"},
    },
    "required": ["condition", "broad_condition", "search_terms", "age", "sex", "location",
                 "lat", "lon", "key_facts"],
    "additionalProperties": False,
}

MATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "matches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nct_id": {"type": "string"},
                    "plain_summary": {"type": "string", "description": "What the trial tests, 8th-grade reading level"},
                    "criteria": {"type": "array", "items": {
                        "type": "object",
                        "properties": {
                            "criterion": {"type": "string", "description":
                                          "One requirement of the trial, in plain words"},
                            "patient_fact": {"type": ["string", "null"], "description":
                                             "The profile fact that settles it; null if the "
                                             "profile does not say"},
                            "status": {"type": "string", "enum": ["met", "failed", "unknown"]},
                        },
                        "required": ["criterion", "patient_fact", "status"],
                        "additionalProperties": False,
                    }},
                    "score": {"type": "integer", "description": "0-100 eligibility likelihood"},
                    "question_for_doctor": {"type": "string", "description":
                                            "One question in the patient's own voice, using I/my "
                                            "and never he/she, e.g. 'Are my kidney tests good "
                                            "enough for this trial?'"},
                },
                "required": ["nct_id", "plain_summary", "criteria", "score",
                             "question_for_doctor"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["matches"],
    "additionalProperties": False,
}


def _call(system: str, user: str, schema: dict, name: str) -> dict:
    resp = _client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_schema",
                         "json_schema": {"name": name, "schema": schema, "strict": True}},
    )
    msg = resp.choices[0].message
    if getattr(msg, "refusal", None):
        raise RuntimeError(f"The model declined this request: {msg.refusal}")
    return json.loads(msg.content)


def extract_profile(patient_text: str) -> dict:
    return _call(
        "You turn a patient's plain-language description into a structured profile for "
        "clinical-trial search. Use standard condition names (e.g. 'type 2 diabetes'). "
        "Infer sex from clear words (dad, mother, he, she, man, woman). "
        "Use null (or UNKNOWN for sex) only when it truly cannot be told.",
        patient_text, PROFILE_SCHEMA, "patient_profile",
    )


def score_trials(profile: dict, trials: list[dict]) -> list[dict]:
    batches = [trials[i:i + BATCH] for i in range(0, len(trials), BATCH)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return [m for ms in pool.map(lambda b: _score_batch(profile, b), batches) for m in ms]


def _score_batch(profile: dict, trials: list[dict]) -> list[dict]:
    compact = [{k: t[k] for k in ("nct_id", "title", "criteria", "min_age", "max_age", "sex")}
               for t in trials]
    out = _call(
        "You are a clinical research coordinator screening a patient against trial "
        "eligibility criteria. Return one entry per trial. Judge only from the criteria text "
        "and the profile. List up to 12 criteria that matter most for this patient. "
        "Use status 'unknown' when the profile does not say. Use 'failed' ONLY when a stated "
        "profile fact contradicts the criterion, never because information is missing. An "
        "exclusion the patient clearly avoids is 'met'. Leave out requirements that cannot "
        "apply to the patient (e.g. pregnancy for a man), and never list the same one twice. A disease-stage or setting "
        "mismatch IS a failure (e.g. trial requires advanced/metastatic disease, patient is "
        "early-stage; trial requires a mutation or receptor type the patient does not have). "
        "Score 0-100: any clear failure scores 20 or less; all key criteria met scores 70+. "
        "Write for patients, not clinicians. This is a screening aid, not medical advice.",
        f"PATIENT PROFILE:\n{json.dumps(profile, indent=2)}\n\nTRIALS:\n{json.dumps(compact, indent=2)}",
        MATCH_SCHEMA, "trial_matches",
    )
    for m in out["matches"]:
        groups = {"met": [], "failed": [], "unknown": []}
        for c in m.pop("criteria"):
            fact = (c["patient_fact"] or "").strip()
            if not fact and c["status"] == "failed":  # no evidence, so not a failure
                c["status"] = "unknown"
            # the model still lists these for men sometimes; a real mismatch (failed) is kept
            if (profile["sex"] == "MALE" and c["status"] != "failed"
                    and PREGNANCY.search(c["criterion"])
                    and "partner" not in c["criterion"].lower()):
                continue
            shown = c["criterion"]
            if c["status"] == "failed":
                shown += f" (you: {fact})"
            groups[c["status"]].append(shown)
        for status, items in groups.items():
            m[f"criteria_{status}"] = items
        # keep scores consistent with the evidence shown
        if m["criteria_failed"]:
            m["score"] = min(m["score"], 20)
        elif len(m["criteria_unknown"]) > len(m["criteria_met"]):
            m["score"] = min(m["score"], 60)  # too much unverified to call it a strong match
    return out["matches"]
