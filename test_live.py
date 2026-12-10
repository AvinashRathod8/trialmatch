"""End-to-end live test with 3 personas.  Run:  python test_live.py"""
import time

from llm import MODEL
from match import DEMO, find_matches

PERSONAS = [
    "I'm a 58-year-old woman in Boston with stage 2 HER2-positive breast cancer. "
    "Finished chemo with trastuzumab in March. I also have type 2 diabetes on metformin.",
    "My dad is 72, lives in Chicago, has had Parkinson's for 6 years, tremor getting worse. "
    "He had a mild heart attack in 2021.",
    DEMO,
]

print(f"Model: {MODEL}\n")
for text in PERSONAS:
    t0 = time.time()
    result = find_matches(text)
    if result["saved_at"]:
        raise SystemExit("FAILED: live search broke and the saved demo result was used")
    profile, trials, matches = result["profile"], result["trials"], result["matches"]
    by_id = {t["nct_id"]: t for t in trials}
    print(f"=== {profile['condition']} | age {profile['age']} | {profile['sex']} | {profile['location']}")
    print(f"    {len(trials)} trials fetched, {len(matches)} scored, {time.time() - t0:.1f}s")
    for m in matches[:5]:
        print(f"    {m['score']:>3}%  {m['nct_id']}  met={len(m['criteria_met'])} "
              f"failed={len(m['criteria_failed'])} unknown={len(m['criteria_unknown'])}  "
              f"{by_id[m['nct_id']]['distance_km']} km  {by_id[m['nct_id']]['nearest_site']}")
        print(f"          {m['plain_summary'][:110]}")
    print()
