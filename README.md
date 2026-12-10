# 🧬 TrialMatch AI

Describe your health situation in your own words and get a list of clinical trials that are
recruiting now, with a plain-language explanation of why each one might or might not fit you.

> **Screening aid only, not medical advice.** Always discuss trials with your doctor.

## The problem

Clinical trial listings are public, but they are written for clinicians. Eligibility rules are
long and technical, so it is hard for patients and families to tell which trials are worth asking
about. TrialMatch AI reads those rules for them and turns the result into questions they can take
to their doctor.

## What it does

- **Understands plain language.** No forms or medical codes: "My dad is 72 and has Parkinson's" works.
- **Searches live data** from ClinicalTrials.gov, using the condition, disease stage and location.
- **Explains every score.** Each trial lists what the patient meets, what likely blocks them, and
  what still needs checking.
- **Shows the nearest site** that is still recruiting, and how far away it is.
- **Suggests a question for the doctor** for each trial.

## How it works

```
Patient's description
   │
   ▼
1. Build a profile (OpenAI)         condition, stage, age, sex, location, key facts
   │
   ▼
2. Search (ClinicalTrials.gov)      recruiting trials within 100 miles; worldwide if too few
   │                                drops trials that rule out the patient's age or sex
   ▼
3. Check eligibility (OpenAI)       up to 30 trials, scored in parallel batches of 8
   │
   ▼
4. Apply score rules (Python)       keeps scores consistent with the evidence shown
   │
   ▼
Ranked results: best score first, then nearest
```

### Keeping the AI honest

The model's scores are not used as they are. Code in `llm.py` applies these rules:

| Rule | Why |
|---|---|
| A requirement counts as "failed" only if the model cites a fact from the patient's profile; otherwise it becomes "need to check" | Missing information is not a failure |
| Any failed requirement caps the score at 20% | One hard block usually rules a trial out |
| More unknown than met requirements caps the score at 60% | Too much is unverified to call it a strong match |

In the app, 🟢 is 70% or more, 🟡 is 40–69%, and 🔴 is below 40%.

## Setup

You need Python 3.10 or newer (built and tested on 3.13) and an OpenAI API key.

1. Install the packages:
   ```
   python -m pip install -r requirements.txt
   ```
2. Copy `.env.example` to a new file named `.env` and put your key in it:
   ```
   OPENAI_API_KEY=sk-...
   ```
   Never commit or share `.env`. It is already listed in `.gitignore`.
3. Start the app:
   ```
   python -m streamlit run app.py --server.port 8501 --server.headless true
   ```
4. Open http://localhost:8501 and click **Find my trials**. A search takes about 15–25 seconds.

The default model is `gpt-5.4-mini`. To use another one, set `OPENAI_MODEL` in `.env`.

## Deploying (free)

1. On https://share.streamlit.io, create an app from this repository with `app.py` as the main file.
2. Under **Advanced settings → Secrets**, add:
   ```toml
   OPENAI_API_KEY = "sk-..."
   ACCESS_CODE = "choose-a-code"
   ```

Every search is billed to the OpenAI key. With `ACCESS_CODE` set, visitors must enter the code
before they can search. Without it, the app is open to anyone with the link.

## Testing

```
python test_live.py
```

This runs three made-up patients through the live services: breast cancer in Boston, Parkinson's
in Chicago and type 1 diabetes in London. It uses your OpenAI key, so each run costs a little. It
also refreshes the saved demo result.

## If the internet fails during a demo

- **The pre-filled demo patient:** the app shows the last saved result, labelled with the date it
  was saved. This only works if the text is unchanged.
- **Any other patient:** the app shows a clear error message.

## Project files

| File | Purpose |
|---|---|
| `app.py` | The web page (Streamlit) |
| `match.py` | Runs the steps in order; holds the demo patient and the saved-result fallback |
| `trials.py` | ClinicalTrials.gov search, age and sex filter, distances |
| `llm.py` | OpenAI calls and score rules |
| `test_live.py` | Live end-to-end test |
| `saved/` | Saved result for the demo patient |
| `cache/` | Saved ClinicalTrials.gov responses (not committed) |

## Privacy

- The patient's description and the profile built from it are sent to OpenAI.
- ClinicalTrials.gov receives only search terms: condition, stage or treatment phrases, and
  approximate location.
- The app does not save what visitors type or their results; only the made-up demo patient's result
  is saved. The `cache/` folder holds public trial data, not patient descriptions.
- Use made-up patients for demos, not real patient data.

## Known limitations

- **Scores are estimates and vary between runs**, because the model does not answer identically
  each time. They have not been validated by clinicians.
- **The AI can make mistakes.** Check the linked ClinicalTrials.gov page before acting on a result.
- **Not every trial is checked.** The app screens up to 30 per search, and reads only the first
  8,000 characters of very long eligibility rules.
- **Distances are approximate**: straight lines from the city centre, not travel distance.

## Next steps

- Ask follow-up questions to settle the "need to check" items
- Support more languages
- Export a one-page summary to take to the doctor
- Have clinicians review a sample of matches to measure accuracy

## Data source

Trial data comes from the [ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api),
run by the U.S. National Library of Medicine. This project is not affiliated with or endorsed by it.
