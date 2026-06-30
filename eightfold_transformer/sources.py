from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from .model import SourceCandidate
from .normalization import EMAIL_RE, PHONE_RE, URL_RE, clean_string, split_items


def parse_recruiter_csv(path: Path) -> list[SourceCandidate]:
    candidates: list[SourceCandidate] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row_index, row in enumerate(reader, start=1):
            source = f"recruiter_csv:{path.name}:row{row_index}"
            candidate = SourceCandidate(source=source)
            add_first(candidate, "candidate_id", row, ["candidate_id", "id"], "csv_column", 0.95)
            add_first(candidate, "full_name", row, ["name", "full_name", "candidate_name"], "csv_column", 0.92)
            add_first(candidate, "emails", row, ["email", "emails", "primary_email"], "csv_column", 0.96, as_list=True)
            add_first(candidate, "phones", row, ["phone", "phones", "mobile"], "csv_column", 0.90, as_list=True)
            add_first(candidate, "location", row, ["location"], "csv_column", 0.78)
            add_first(candidate, "headline", row, ["title", "headline"], "csv_column", 0.72)
            links = [first_present(row, [name]) for name in ["linkedin", "github", "portfolio"]]
            candidate.add("links", [link for link in links if link], "csv_column", 0.82)
            add_first(candidate, "skills", row, ["skills", "skill_set"], "csv_column", 0.74, as_list=True)
            company = first_present(row, ["current_company", "company", "employer"])
            title = first_present(row, ["title", "current_title", "role"])
            if company or title:
                candidate.add(
                    "experience",
                    [{"company": company, "title": title, "start": None, "end": None, "summary": "Current role from recruiter CSV"}],
                    "csv_current_role",
                    0.68,
                )
            if candidate.evidences:
                candidates.append(candidate)
    return candidates


def parse_ats_json(path: Path) -> list[SourceCandidate]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    records = raw if isinstance(raw, list) else raw.get("candidates", raw.get("records", [raw]))
    candidates: list[SourceCandidate] = []
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            continue
        candidate = SourceCandidate(source=f"ats_json:{path.name}:record{index}")
        candidate.add("candidate_id", get_any(record, ["candidateRef", "candidate_id", "id", "person.id"]), "json_alias", 0.90)
        candidate.add("full_name", get_any(record, ["candidate_name", "legalName", "fullName", "person.name"]), "json_alias", 0.90)
        candidate.add("emails", get_any(record, ["contact.emails", "emailAddress", "emails", "person.email"]), "json_alias", 0.95)
        candidate.add("phones", get_any(record, ["contact.mobile", "phoneNumber", "phones", "person.phone"]), "json_alias", 0.88)
        location = get_any(record, ["location", "address"])
        if not location:
            city = get_any(record, ["city", "address.city"])
            region = get_any(record, ["state", "region", "address.state"])
            country = get_any(record, ["country", "address.country"])
            location = {"city": city, "region": region, "country": country}
        candidate.add("location", location, "json_alias", 0.80)
        candidate.add("headline", get_any(record, ["headline", "role_current", "jobTitle", "currentRole"]), "json_alias", 0.76)
        candidate.add("years_experience", get_any(record, ["yearsExperience", "exp_years", "experienceYears"]), "json_alias", 0.80)
        candidate.add("skills", get_any(record, ["skill_set", "competencies", "skills"]), "json_alias", 0.82)
        candidate.add("links", get_any(record, ["links", "profiles", "urls"]), "json_alias", 0.84)
        candidate.add("experience", normalize_json_jobs(get_any(record, ["employment_history", "jobs", "experience"])), "json_alias", 0.82)
        candidate.add("education", normalize_json_education(get_any(record, ["schools", "educationHistory", "education"])), "json_alias", 0.78)
        if candidate.evidences:
            candidates.append(candidate)
    return candidates


def parse_notes(path: Path) -> list[SourceCandidate]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    candidate = parse_free_text(text, f"notes:{path.name}", default_confidence=0.68)
    return [candidate] if candidate.evidences else []


def parse_resume(path: Path) -> list[SourceCandidate]:
    text = read_resume_text(path)
    candidate = parse_free_text(text, f"resume:{path.name}", default_confidence=0.76)
    return [candidate] if candidate.evidences else []


def read_resume_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore
        except Exception:
            return ""
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    return path.read_text(encoding="utf-8", errors="ignore")


def parse_free_text(text: str, source: str, default_confidence: float) -> SourceCandidate:
    candidate = SourceCandidate(source=source)
    candidate.add("full_name", labelled_value(text, ["Candidate", "Name"]), "label_regex", default_confidence + 0.08)
    if not candidate.values("full_name"):
        first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if first_line and len(first_line.split()) <= 5 and "@" not in first_line and not first_line.lower().startswith(("skills", "experience")):
            candidate.add("full_name", first_line, "first_line_heuristic", default_confidence - 0.04)
    candidate.add("emails", EMAIL_RE.findall(text), "email_regex", min(default_confidence + 0.16, 0.98))
    candidate.add("phones", PHONE_RE.findall(text), "phone_regex", default_confidence + 0.10)
    candidate.add("location", labelled_value(text, ["Location", "Based in"]), "label_regex", default_confidence)
    candidate.add("headline", labelled_value(text, ["Headline", "Current role", "Title"]), "label_regex", default_confidence)
    years = re.search(r"\b(\d{1,2}(?:\.\d)?)\+?\s+years?\b", text, re.IGNORECASE)
    if years:
        candidate.add("years_experience", float(years.group(1)), "years_regex", default_confidence + 0.02)
    candidate.add("links", URL_RE.findall(text), "url_regex", default_confidence + 0.08)
    skills = section_items(text, "skills") or split_items(labelled_value(text, ["Skills"]) or "")
    candidate.add("skills", skills, "skills_section", default_confidence)
    experience = extract_experience_lines(text)
    candidate.add("experience", experience, "experience_line_regex", default_confidence - 0.02)
    education = extract_education(text)
    candidate.add("education", education, "education_regex", default_confidence - 0.04)
    return candidate


def labelled_value(text: str, labels: list[str]) -> str | None:
    for label in labels:
        pattern = re.compile(rf"^\s*{re.escape(label)}\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
        match = pattern.search(text)
        if match:
            return clean_string(match.group(1))
    return None


def section_items(text: str, name: str) -> list[str]:
    pattern = re.compile(rf"^\s*{re.escape(name)}\s*:?\s*(.*)$", re.IGNORECASE | re.MULTILINE)
    match = pattern.search(text)
    if not match:
        return []
    inline = match.group(1).strip()
    if inline:
        return split_items(inline)
    lines: list[str] = []
    for line in text[match.end() :].splitlines():
        stripped = line.strip(" -\t")
        if not stripped:
            if lines:
                break
            continue
        if re.match(r"^[A-Z][A-Za-z ]{2,}:$", stripped):
            break
        lines.append(stripped)
    return split_items(", ".join(lines))


def extract_experience_lines(text: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    patterns = [
        re.compile(
            r"(?P<title>[A-Za-z][A-Za-z /+-]+?)\s+at\s+(?P<company>[A-Za-z0-9 .&-]+?)(?:,|\s+-)\s*(?P<start>(?:19|20)\d{2}(?:[-/]\d{2})?)\s*(?:to|-)\s*(?P<end>Present|Current|(?:19|20)\d{2}(?:[-/]\d{2})?)",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?P<company>[A-Za-z0-9 .&-]+?)\s+-\s+(?P<title>[A-Za-z][A-Za-z /+-]+?)\s+\((?P<start>(?:19|20)\d{2}(?:[-/]\d{2})?)\s*(?:to|-)\s*(?P<end>Present|Current|(?:19|20)\d{2}(?:[-/]\d{2})?)\)",
            re.IGNORECASE,
        ),
    ]
    for line in text.splitlines():
        for pattern in patterns:
            match = pattern.search(line.strip())
            if match:
                results.append(
                    {
                        "company": clean_string(match.group("company")),
                        "title": clean_string(match.group("title")),
                        "start": match.group("start"),
                        "end": match.group("end"),
                        "summary": clean_string(line),
                    }
                )
                break
    return results


def extract_education(text: str) -> list[dict[str, Any]]:
    value = labelled_value(text, ["Education"])
    if not value:
        return []
    year_match = re.search(r"\b((?:19|20)\d{2})\b", value)
    degree_match = re.search(r"\b(B\.?Tech|M\.?Tech|BS|MS|BSc|MSc|MBA|PhD|Bachelor|Master)[^,;-]*", value, re.IGNORECASE)
    parts = [part.strip() for part in re.split(r"[,;]", value) if part.strip()]
    degree_index = next((index for index, part in enumerate(parts) if re.search(r"\b(B\.?Tech|M\.?Tech|BS|MS|BSc|MSc|MBA|PhD|Bachelor|Master)\b", part, re.IGNORECASE)), None)
    institution = ", ".join(parts[:degree_index]) if degree_index else parts[0]
    return [
        {
            "institution": institution,
            "degree": clean_string(degree_match.group(0)) if degree_match else None,
            "field": None,
            "end_year": int(year_match.group(1)) if year_match else None,
        }
    ]


def add_first(
    candidate: SourceCandidate,
    field_name: str,
    row: dict[str, Any],
    names: list[str],
    method: str,
    confidence: float,
    as_list: bool = False,
) -> None:
    value = first_present(row, names)
    if value is None:
        return
    candidate.add(field_name, split_items(value) if as_list else value, method, confidence)


def first_present(row: dict[str, Any], names: list[str]) -> Any:
    lowered = {key.lower(): value for key, value in row.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None and str(value).strip():
            return value
    return None


def get_any(record: dict[str, Any], paths: list[str]) -> Any:
    for path in paths:
        current: Any = record
        for part in path.split("."):
            if not isinstance(current, dict) or part not in current:
                current = None
                break
            current = current[part]
        if current not in (None, "", []):
            return current
    return None


def normalize_json_jobs(value: Any) -> list[dict[str, Any]]:
    if not value:
        return []
    records = value if isinstance(value, list) else [value]
    jobs: list[dict[str, Any]] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        jobs.append(
            {
                "company": get_any(record, ["company", "employer", "org"]),
                "title": get_any(record, ["title", "role"]),
                "start": get_any(record, ["start", "from"]),
                "end": get_any(record, ["end", "to"]),
                "summary": get_any(record, ["summary", "description"]),
            }
        )
    return jobs


def normalize_json_education(value: Any) -> list[dict[str, Any]]:
    if not value:
        return []
    records = value if isinstance(value, list) else [value]
    education: list[dict[str, Any]] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        education.append(
            {
                "institution": get_any(record, ["institution", "school", "name"]),
                "degree": get_any(record, ["degree"]),
                "field": get_any(record, ["field", "major"]),
                "end_year": get_any(record, ["end_year", "graduationYear", "grad_year"]),
            }
        )
    return education
