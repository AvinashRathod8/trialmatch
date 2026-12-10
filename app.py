"""TrialMatch AI — Streamlit UI.  Run:  streamlit run app.py"""
import hmac
import os
import time

import streamlit as st

from match import DEMO, find_matches

st.set_page_config(page_title="TrialMatch AI", page_icon="🧬", layout="wide")
st.title("🧬 TrialMatch AI")
st.caption("Describe your situation in your own words. We find recruiting clinical trials "
           "and explain, criterion by criterion, whether you might qualify.")
st.warning("Screening aid only — not medical advice. Always discuss trials with your doctor.", icon="⚠️")

# Searches are billed to our OpenAI key, so a public deployment sets ACCESS_CODE.
# Without it (e.g. on a laptop) the app is open.
ACCESS_CODE = os.getenv("ACCESS_CODE", "").strip()
if ACCESS_CODE and not st.session_state.get("unlocked"):
    with st.form("access"):
        entered = st.text_input("Access code", type="password")
        if st.form_submit_button("Continue", type="primary"):
            if hmac.compare_digest(entered.strip().encode(), ACCESS_CODE.encode()):
                st.session_state["unlocked"] = True
                st.rerun()
            time.sleep(1)  # slows down guessing
            st.error("That code isn't right. Please try again.")
    st.stop()


def bullets(items: list[str], if_empty: str) -> str:
    return "".join(f"\n- {x}" for x in items) or f"\n{if_empty}"


text = st.text_area("Tell us about yourself", value=DEMO, height=130)

if st.button("Find my trials", type="primary"):
    with st.status("Working…", expanded=True) as status:
        try:
            result = find_matches(text, log=st.write)
        except Exception as e:
            print(f"Search failed: {e!r}")  # details for the terminal, not the audience
            status.update(label="Search failed", state="error")
            st.error("We couldn't reach the trial search or AI service. "
                     "Check the internet connection and try again.")
            st.stop()
        st.json(result["profile"], expanded=False)
        status.update(label=f"Done — {len(result['matches'])} trials screened", state="complete",
                      expanded=False)

    if result["saved_at"]:
        st.info(f"Live search is unavailable. Showing results saved on {result['saved_at']}.", icon="💾")
    if not result["matches"]:
        st.info("No recruiting trials found. Try naming the condition more generally.")
    elif result["matches"][0]["score"] < 40:
        st.info("None of these trials looks like a good fit. The reasons are listed under each one.")

    by_id = {t["nct_id"]: t for t in result["trials"]}
    for i, m in enumerate(result["matches"]):
        t = by_id[m["nct_id"]]
        site = t["nearest_site"] or "see listing"
        km = t["distance_km"]
        # distances are from the city centre, so don't pretend to be exact up close
        dist = None if km is None else "under 5 km" if km < 5 else f"~{km:,} km"
        away = f" · {dist} away" if dist else ""
        icon = "🟢" if m["score"] >= 70 else "🟡" if m["score"] >= 40 else "🔴"
        with st.expander(f"{icon} {m['score']}% · {t['title']}{away}",
                         expanded=i == 0 and m["score"] >= 40):
            st.markdown(f"**What it tests:** {m['plain_summary']}")
            c1, c2, c3 = st.columns(3)
            c1.markdown("**✅ You meet**\n" + bullets(m["criteria_met"], "Nothing confirmed yet"))
            c2.markdown("**❌ Likely blocks you**\n" + bullets(m["criteria_failed"], "Nothing found"))
            c3.markdown("**❔ Need to check**\n" + bullets(m["criteria_unknown"], "Nothing found"))
            st.info(f"Ask your doctor: {m['question_for_doctor']}")
            if dist:
                site += f" ({dist})"
            more = f" + {t['site_count'] - 1} more" if t["site_count"] > 1 else ""
            label = "Nearest recruiting site" if dist else "Site"
            st.caption(f"Phase: {', '.join(t['phases']) or 'N/A'} · {label}: {site}{more} · "
                       f"[{t['nct_id']} on ClinicalTrials.gov]({t['url']})")
