# Eightfold Candidate Data Transformer

A deterministic, explainable pipeline that turns messy candidate inputs into one canonical profile per candidate, then projects that profile into a runtime-configurable output shape.

Built for the Eightfold Engineering Intern assignment by Dhruv Agrawal.

## What it handles

- Structured sources:
  - Recruiter CSV export
  - ATS JSON blobs with source-specific field names
- Unstructured sources:
  - Recruiter notes (`.txt`)
  - Resume prose (`.txt`, `.pdf` when `pypdf` is installed)
- Merge behavior:
  - Deduplicates candidates by email, phone, explicit id, then name
  - Normalizes email, phone, dates, country, links, and skill names
  - Resolves conflicts with source reliability + extraction confidence
  - Keeps per-field provenance and confidence
- Output behavior:
  - Default canonical schema
  - Runtime projection config with field selection, renaming, normalization, confidence/provenance toggles, and missing-value policy

## Quick start

Requires Python 3.10+. The transformer and tests use only the Python standard library.

```powershell
python -m eightfold_transformer --out output/default_profile.json
```

That command uses the sample inputs in `samples/` and the default schema config in `configs/default.json`.

Run a custom projection:

```powershell
python -m eightfold_transformer --config configs/custom_projection.json --out output/custom_profile.json
```

Run with explicit inputs:

```powershell
python -m eightfold_transformer `
  --csv samples/recruiter_export.csv `
  --ats-json samples/ats_blob.json `
  --notes samples/recruiter_notes.txt `
  --resume samples/resume_dhruv.txt `
  --config configs/default.json `
  --out output/default_profile.json
```

Run tests:

```powershell
python -m unittest discover -s tests
```

Generate the one-page design PDF:

```powershell
python -m pip install reportlab
python scripts/generate_design_pdf.py
```

The PDF is written to `output/pdf/Dhruv Agrawal_dhruvagrawal963@gmail.com_Eightfold.pdf`.

## Input formats

### Recruiter CSV

Expected fields are common recruiter export names:

- `candidate_id`
- `name`
- `email`
- `phone`
- `current_company`
- `title`
- `location`
- `linkedin`
- `skills`

Unknown columns are ignored.

### ATS JSON

The ATS parser accepts a single object or a list of objects. It intentionally supports non-canonical field names such as:

- `candidateRef`, `person.id`
- `candidate_name`, `legalName`, `fullName`
- `contact.emails`, `emailAddress`
- `contact.mobile`, `phoneNumber`
- `work.current_employer`, `currentEmployer`
- `role_current`, `jobTitle`
- `skill_set`, `competencies`
- `employment_history`, `jobs`
- `schools`, `educationHistory`

### Notes and resumes

Free text extraction is deliberately conservative. It uses regular expressions and section cues for:

- emails, phones, profile links
- `Name:`, `Candidate:`, `Location:`, `Headline:`, `Experience:`
- skills after `Skills:` or inside a skills section
- education after `Education:`
- work lines such as `Software Engineer at Acme, 2023-01 to Present`

Unknown or ambiguous text is left empty instead of invented.

## Config format

`configs/default.json` emits the canonical schema. `configs/custom_projection.json` shows renaming and remapping:

```json
{
  "fields": [
    { "path": "full_name", "type": "string", "required": true },
    { "path": "primary_email", "from": "emails[0]", "type": "string", "required": true },
    { "path": "phone", "from": "phones[0]", "type": "string", "normalize": "E164" },
    { "path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical" }
  ],
  "include_confidence": true,
  "include_provenance": false,
  "on_missing": "null"
}
```

Supported `on_missing` values:

- `null`: include missing fields as `null`
- `omit`: omit missing fields
- `error`: fail validation

## Produced output

Run output from the sample data is committed under `output/`:

- `output/default_profile.json`
- `output/custom_profile.json`

The default command emits one JSON object when the inputs merge to one candidate. If multiple candidates are found, it emits:

```json
{ "profiles": [ ... ] }
```

## Design choices and assumptions

- Deterministic first: no LLM calls and no nondeterministic network fetches are used in the core pipeline.
- Evidence first: parsers emit observations with source, method, and confidence; merge code is the only place that decides winners.
- Reliability model: ATS and resume evidence generally outrank notes, while direct contact fields from CSV remain strong. Ties are broken by source name and value string for repeatability.
- Conflict policy: scalar fields choose one winner; multi-value fields dedupe and keep all reasonable values; missing or garbage values become `null` or empty lists.
- Phone normalization: 10-digit numbers are assumed US and converted to `+1...`; 11-digit US numbers beginning with `1` also normalize; other international numbers must already include enough digits to be represented with `+`.
- Candidate matching: email is strongest, then phone, then explicit id, then normalized name. In production I would add a stricter identity graph and review queue for weak name-only matches.

## Demo script

For a two-minute recording:

1. Show `README.md` and the pipeline diagram in the PDF.
2. Run `python -m eightfold_transformer --out output/default_profile.json`.
3. Open `output/default_profile.json` and point out `full_name`, normalized `phones`, canonical `skills`, and `provenance`.
4. Run `python -m eightfold_transformer --config configs/custom_projection.json --out output/custom_profile.json`.
5. Open `output/custom_profile.json` and point out field renaming, `skills[].name` projection, and confidence/provenance toggles.
6. Run `python -m unittest discover -s tests` and mention the conflict-resolution edge test.
