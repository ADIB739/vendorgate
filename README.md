# VendorGate — Vendor Onboarding Verification

Takes a real vendor submission — a **form**, a **PDF**, a **CSV row**, or just a
**prospect name** — runs it through a deterministic verification pipeline, and
produces a clear status (**Approved / Pending / Rejected**) with the reasoning
visible and an auto-generated message back to the vendor.

It runs live: a FastAPI backend executes the real logic, a browser UI shows each
stage as it happens, and a dashboard keeps the audit trail across runs.

---

## Quick start

```bash
# from the project root (the zamp folder)
python -m venv .venv
.venv\Scripts\activate            # Windows  (use: source .venv/bin/activate on mac/linux)
pip install -r requirements.txt

python samples/make_pdfs.py       # generate the sample PDFs (one time)
python run.py                     # then open http://127.0.0.1:8000
```

---

## How it works

Every input type is converted by an **adapter** into one common `Submission`
object. After that, a single shared pipeline runs — so a PDF and a form are
treated identically downstream.

```
PDF / Form / CSV / Name  ->  adapter  ->  Submission  ->  pipeline  ->  decision + message + audit
```

### The pipeline (each stage emits "findings")

| Stage | What it checks | File |
|-------|----------------|------|
| Intake & normalise | ISO country codes, strip whitespace & corporate suffixes | `app/normalize.py` |
| Completeness | required fields present (config-driven, per country) | `app/checks.py` |
| Format | tax-ID pattern per country, **IBAN mod-97 checksum**, email | `app/checks.py` |
| Cross-field | name vs bank holder (fuzzy), tax-ID country vs declared, 3-country triangulation | `app/checks.py` |
| Documents | required docs attached + extracted content matches the form | `app/checks.py` |
| Screening | sanctions / watchlist + duplicate vendor (behind a swappable interface) | `app/screening.py` |

### The decision (`app/decision.py`)

Pure function of the findings — so it's reproducible and auditable:

```
any BLOCKER   -> REJECTED
else FIXABLE  -> PENDING   (+ route to human if a finding flags review)
else          -> APPROVED
```

Findings carry a **severity** (`BLOCKER` / `FIXABLE` / `INFO`), a machine
**code**, and an **evidence** object (the raw values), which is exactly what
lands in the audit log.

---

## The four edge cases

Each is a ready-to-run example in the **Form** tab's "Load an example" menu, and
as a JSON file in `samples/`.

1. **Fuzzy name mismatch** — `Acme`-style company vs. a different account holder
   ("BO Holdings Overseas SA"). A similarity score below threshold → **Pending**,
   *not* an auto-reject. Shows tuned fuzzy matching rather than exact match.
2. **Valid tax ID, wrong country** — a perfectly valid *UK* VAT number declared
   under *Germany*. Only visible by cross-referencing fields → **Pending**.
3. **Sanctions hit** — company matches a denied-parties entry → **Rejected** +
   human escalation. The one stage that can force an outright reject.
4. **Three-country inconsistency** — operating / tax / bank countries all differ.
   Could be a legit multinational or laundering → **Pending with mandatory
   human review** (the system refuses to auto-decide).

Plus the **prospect-name-only** input: the minimum possible input, which comes
back Pending with a complete checklist — proving "incomplete" is a handled state.

---

## Where production hooks go

- **LLM document extraction** — `app/extractors.py::extract_fields_from_text` is
  the single seam. It's deterministic today (runs with no API key); swap the body
  for a Claude call and nothing else changes.
- **Real screening** — implement the `ScreeningProvider` protocol in
  `app/screening.py` and pass it to the pipeline.
- **Database** — `app/storage.py` is append-only JSON; swap for Postgres behind
  the same functions.
- **PII** — banking details are redacted before anything is written to the log.

---

## Project layout

```
app/
  main.py          FastAPI routes + live run (background worker + polling)
  models.py        typed schemas (Submission, Finding, RunResult)
  reference_data.py tax patterns, country aliases, required fields, sanctions list
  normalize.py     normalisation + fuzzy matching
  adapters.py      form / csv / name / pdf  ->  Submission
  extractors.py    PDF text -> fields (LLM seam)
  checks.py        the validation stages
  screening.py     sanctions + duplicate (swappable interface)
  decision.py      findings -> status
  communicate.py   findings -> vendor message
  storage.py       append-only audit log
  pipeline.py      orchestrator (sync + streamed)
web/               single-page UI (new run / live run / dashboard)
samples/           example inputs + the 4 edge cases + PDF generator
```
