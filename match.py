"""The whole pipeline: description -> profile -> trials -> scored matches.

Only the demo patient's results are saved to disk (as a fallback if the network fails on
stage). Anything else a visitor types is never stored here.
"""
import json
from datetime import datetime
from pathlib import Path

from llm import extract_profile, score_trials
from trials import find_candidates

DEMO = ("I'm 34, male, in London. Diagnosed with type 1 diabetes 10 years ago, using an "
        "insulin pump. My HbA1c is around 8.")
BACKUP = Path(__file__).parent / "saved" / "demo_result.json"


def find_matches(text: str, log=lambda msg: None) -> dict:
    """Return {profile, trials, matches, saved_at}. saved_at is set only for a saved result."""
    is_demo = text.split() == DEMO.split()
    try:
        result = _run(text, log)
    except Exception:
        if is_demo and BACKUP.exists():
            return json.loads(BACKUP.read_text(encoding="utf-8"))
        raise
    if is_demo and result["matches"]:
        BACKUP.parent.mkdir(exist_ok=True)
        saved = {**result, "saved_at": datetime.now().strftime("%d %b %Y, %H:%M")}
        BACKUP.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    return result


def _run(text: str, log) -> dict:
    log("Understanding your description…")
    profile = extract_profile(text)
    log(f"Searching ClinicalTrials.gov for **{profile['condition']}**…")
    trials = find_candidates(profile)
    log(f"Found {len(trials)} recruiting trials open to your age and sex. Checking eligibility…")
    matches = score_trials(profile, trials) if trials else []

    distance = {t["nct_id"]: t["distance_km"] for t in trials}
    matches = [m for m in matches if m["nct_id"] in distance]
    # best score first; among equal scores, nearest first
    matches.sort(key=lambda m: (-m["score"], distance[m["nct_id"]] is None,
                                distance[m["nct_id"]] or 0))
    return {"profile": profile, "trials": trials, "matches": matches, "saved_at": None}
