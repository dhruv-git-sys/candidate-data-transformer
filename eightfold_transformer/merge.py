from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from typing import Any

from .model import Evidence, SourceCandidate
from .normalization import (
    canonical_skill,
    clean_string,
    link_kind,
    normalize_date,
    normalize_email,
    normalize_link,
    normalize_location,
    normalize_phone,
    split_items,
)


SOURCE_RELIABILITY = {
    "ats_json": 0.94,
    "recruiter_csv": 0.90,
    "resume": 0.84,
    "notes": 0.72,
}


def build_profiles(candidates: list[SourceCandidate]) -> list[dict[str, Any]]:
    groups = group_candidates(candidates)
    return [merge_group(group) for group in groups]


def group_candidates(candidates: list[SourceCandidate]) -> list[list[SourceCandidate]]:
    groups: list[list[SourceCandidate]] = []
    group_keys: list[set[str]] = []
    for candidate in candidates:
        keys = identity_keys(candidate)
        match_index = next((index for index, existing in enumerate(group_keys) if keys & existing), None)
        if match_index is None:
            groups.append([candidate])
            group_keys.append(set(keys))
        else:
            groups[match_index].append(candidate)
            group_keys[match_index].update(keys)
    return groups


def identity_keys(candidate: SourceCandidate) -> set[str]:
    keys: set[str] = set()
    for evidence in candidate.evidences:
        if evidence.field == "candidate_id":
            text = clean_string(evidence.value)
            if text:
                keys.add("id:" + text.lower())
        elif evidence.field == "emails":
            for email in values_as_list(evidence.value):
                normalized = normalize_email(email)
                if normalized:
                    keys.add("email:" + normalized)
        elif evidence.field == "phones":
            for phone in values_as_list(evidence.value):
                normalized = normalize_phone(phone)
                if normalized:
                    keys.add("phone:" + normalized)
        elif evidence.field == "full_name":
            text = clean_string(evidence.value)
            if text:
                keys.add("name:" + re.sub(r"[^a-z0-9]+", "", text.lower()))
    if not keys:
        keys.add("source:" + candidate.source)
    return keys


def merge_group(group: list[SourceCandidate]) -> dict[str, Any]:
    evidences = [evidence for candidate in group for evidence in candidate.evidences]
    provenance: list[dict[str, Any]] = []
    canonical: dict[str, Any] = {
        "candidate_id": None,
        "full_name": None,
        "emails": [],
        "phones": [],
        "location": {"city": None, "region": None, "country": None},
        "links": {"linkedin": None, "github": None, "portfolio": None, "other": []},
        "headline": None,
        "years_experience": None,
        "skills": [],
        "experience": [],
        "education": [],
        "provenance": provenance,
        "overall_confidence": 0.0,
    }

    canonical["candidate_id"] = choose_scalar(evidences, "candidate_id", normalize_id, provenance)
    canonical["full_name"] = choose_scalar(evidences, "full_name", clean_string, provenance)
    canonical["headline"] = choose_scalar(evidences, "headline", clean_string, provenance)
    canonical["years_experience"] = choose_scalar(evidences, "years_experience", normalize_years, provenance)
    canonical["emails"] = merge_list(evidences, "emails", normalize_email, provenance)
    canonical["phones"] = merge_list(evidences, "phones", normalize_phone, provenance)
    canonical["location"] = merge_location(evidences, provenance)
    canonical["links"] = merge_links(evidences, provenance)
    canonical["skills"] = merge_skills(evidences, provenance)
    canonical["experience"] = merge_experience(evidences, provenance)
    canonical["education"] = merge_education(evidences, provenance)

    if canonical["candidate_id"] is None:
        canonical["candidate_id"] = stable_candidate_id(canonical)
        provenance.append({"field": "candidate_id", "source": "system", "method": "stable_hash"})

    canonical["overall_confidence"] = round(overall_confidence(canonical, evidences), 3)
    return canonical


def choose_scalar(
    evidences: list[Evidence],
    field_name: str,
    normalizer: Any,
    provenance: list[dict[str, Any]],
) -> Any:
    scored: list[tuple[float, str, Any, Evidence]] = []
    for evidence in evidences:
        if evidence.field != field_name:
            continue
        normalized = normalizer(evidence.value)
        if normalized is None:
            continue
        scored.append((scalar_score(field_name, normalized, evidence), str(normalized), normalized, evidence))
    if not scored:
        return None
    scored.sort(key=lambda item: (-item[0], item[1], item[3].source))
    winning_score, _, value, evidence = scored[0]
    provenance.append(
        {
            "field": field_name,
            "source": evidence.source,
            "method": evidence.method,
            "confidence": round(winning_score, 3),
        }
    )
    return value


def merge_list(
    evidences: list[Evidence],
    field_name: str,
    normalizer: Any,
    provenance: list[dict[str, Any]],
) -> list[Any]:
    grouped: dict[Any, list[Evidence]] = defaultdict(list)
    for evidence in evidences:
        if evidence.field != field_name:
            continue
        for value in values_as_list(evidence.value):
            normalized = normalizer(value)
            if normalized is None:
                continue
            grouped[normalized].append(evidence)
    best: dict[Any, tuple[float, Evidence]] = {}
    for normalized, value_evidences in grouped.items():
        combined_score = 1 - math.prod(1 - min(score(evidence), 0.99) for evidence in value_evidences)
        best_evidence = sorted(value_evidences, key=lambda evidence: (-score(evidence), evidence.source))[0]
        best[normalized] = (combined_score, best_evidence)
    results = [value for value, _ in sorted(best.items(), key=lambda item: (-item[1][0], str(item[0])))]
    for value in results:
        evidence_score, evidence = best[value]
        provenance.append(
            {
                "field": field_name,
                "source": evidence.source,
                "method": evidence.method,
                "confidence": round(evidence_score, 3),
            }
        )
    return results


def merge_location(evidences: list[Evidence], provenance: list[dict[str, Any]]) -> dict[str, str | None]:
    parts: dict[str, str | None] = {"city": None, "region": None, "country": None}
    part_scores: dict[str, tuple[float, Evidence]] = {}
    for evidence in evidences:
        if evidence.field != "location":
            continue
        normalized = normalize_location(evidence.value)
        if not normalized:
            continue
        for key in parts:
            value = normalized.get(key)
            if not value:
                continue
            evidence_score = score(evidence)
            if key not in part_scores or evidence_score > part_scores[key][0]:
                parts[key] = value
                part_scores[key] = (evidence_score, evidence)
    for key, value in parts.items():
        if value is None or key not in part_scores:
            continue
        evidence_score, evidence = part_scores[key]
        provenance.append(
            {
                "field": f"location.{key}",
                "source": evidence.source,
                "method": evidence.method,
                "confidence": round(evidence_score, 3),
            }
        )
    return parts


def merge_links(evidences: list[Evidence], provenance: list[dict[str, Any]]) -> dict[str, Any]:
    links: dict[str, Any] = {"linkedin": None, "github": None, "portfolio": None, "other": []}
    best_scalar: dict[str, tuple[float, str, Evidence]] = {}
    other: dict[str, tuple[float, Evidence]] = {}
    for evidence in evidences:
        if evidence.field != "links":
            continue
        for raw in values_as_list(evidence.value):
            url = normalize_link(raw)
            if not url:
                continue
            kind = link_kind(url)
            evidence_score = score(evidence)
            if kind == "other":
                if url not in other or evidence_score > other[url][0]:
                    other[url] = (evidence_score, evidence)
            elif kind not in best_scalar or evidence_score > best_scalar[kind][0]:
                best_scalar[kind] = (evidence_score, url, evidence)
    for kind, value in best_scalar.items():
        evidence_score, url, evidence = value
        links[kind] = url
        provenance.append({"field": f"links.{kind}", "source": evidence.source, "method": evidence.method, "confidence": round(evidence_score, 3)})
    links["other"] = [url for url, _ in sorted(other.items(), key=lambda item: (-item[1][0], item[0]))]
    for url in links["other"]:
        evidence_score, evidence = other[url]
        provenance.append({"field": "links.other", "source": evidence.source, "method": evidence.method, "confidence": round(evidence_score, 3)})
    return links


def merge_skills(evidences: list[Evidence], provenance: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[Evidence]] = defaultdict(list)
    for evidence in evidences:
        if evidence.field != "skills":
            continue
        for value in values_as_list(evidence.value):
            skill = canonical_skill(value)
            if skill:
                grouped[skill].append(evidence)
    skills: list[dict[str, Any]] = []
    for skill, skill_evidences in grouped.items():
        source_names = sorted({evidence.source for evidence in skill_evidences})
        confidence = 1 - math.prod(1 - min(score(evidence), 0.99) for evidence in skill_evidences)
        skills.append({"name": skill, "confidence": round(confidence, 3), "sources": source_names})
        for evidence in skill_evidences:
            provenance.append({"field": "skills", "source": evidence.source, "method": evidence.method, "confidence": round(score(evidence), 3)})
    skills.sort(key=lambda item: (-item["confidence"], item["name"]))
    return skills


def merge_experience(evidences: list[Evidence], provenance: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = merge_record_list(evidences, "experience", ["company", "title", "start"], normalize_experience, provenance)
    companies_with_dates = {str(record.get("company")).lower() for record in records if record.get("company") and record.get("start")}
    return [
        record
        for record in records
        if record.get("start") or str(record.get("company")).lower() not in companies_with_dates
    ]


def merge_education(evidences: list[Evidence], provenance: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return merge_record_list(evidences, "education", ["institution", "end_year"], normalize_education, provenance)


def merge_record_list(
    evidences: list[Evidence],
    field_name: str,
    key_fields: list[str],
    normalizer: Any,
    provenance: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    best: dict[str, tuple[float, dict[str, Any], Evidence]] = {}
    for evidence in evidences:
        if evidence.field != field_name:
            continue
        for raw in values_as_list(evidence.value):
            if not isinstance(raw, dict):
                continue
            normalized = normalizer(raw)
            if not any(normalized.values()):
                continue
            key = "|".join(str(normalized.get(key_field) or "").lower() for key_field in key_fields)
            if key == "||":
                key = hashlib.sha1(repr(normalized).encode("utf-8")).hexdigest()
            evidence_score = score(evidence)
            current = best.get(key)
            if current is None:
                best[key] = (evidence_score, normalized, evidence)
            else:
                merged = {**current[1], **{k: v for k, v in normalized.items() if v not in (None, "", [])}}
                if evidence_score > current[0]:
                    best[key] = (evidence_score, merged, evidence)
                else:
                    best[key] = (current[0], merged, current[2])
    records = [record for _, record, _ in sorted(best.values(), key=lambda item: (str(item[1].get("start") or "9999-99"), str(item[1].get(key_fields[0]) or "")))]
    for _, _, evidence in best.values():
        provenance.append({"field": field_name, "source": evidence.source, "method": evidence.method, "confidence": round(score(evidence), 3)})
    return records


def normalize_experience(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "company": clean_string(record.get("company")),
        "title": clean_string(record.get("title")),
        "start": normalize_date(record.get("start")),
        "end": normalize_date(record.get("end")),
        "summary": clean_string(record.get("summary")),
    }


def normalize_education(record: dict[str, Any]) -> dict[str, Any]:
    end_year = record.get("end_year")
    try:
        end_year = int(end_year) if end_year not in (None, "") else None
    except (TypeError, ValueError):
        end_year = None
    return {
        "institution": clean_string(record.get("institution")),
        "degree": clean_string(record.get("degree")),
        "field": clean_string(record.get("field")),
        "end_year": end_year,
    }


def score(evidence: Evidence) -> float:
    prefix = evidence.source.split(":", 1)[0]
    reliability = SOURCE_RELIABILITY.get(prefix, 0.70)
    return max(0.0, min(1.0, evidence.confidence * reliability))


def scalar_score(field_name: str, value: Any, evidence: Evidence) -> float:
    base = score(evidence)
    if field_name == "full_name" and isinstance(value, str):
        tokens = value.split()
        initial_penalty = 0.025 if any(token.endswith(".") and len(token) <= 2 for token in tokens) else 0.0
        fullness_bonus = min(len(re.sub(r"[^A-Za-z]", "", value)) / 400, 0.035)
        return min(1.0, base + fullness_bonus - initial_penalty)
    return base


def values_as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return split_items(value)


def normalize_id(value: Any) -> str | None:
    text = clean_string(value)
    return text if text else None


def normalize_years(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        match = re.search(r"\d+(?:\.\d+)?", str(value))
        return float(match.group(0)) if match else None


def stable_candidate_id(canonical: dict[str, Any]) -> str:
    basis = canonical.get("emails") or canonical.get("phones") or [canonical.get("full_name") or "unknown"]
    digest = hashlib.sha1("|".join(map(str, basis)).encode("utf-8")).hexdigest()[:12]
    return f"cand_{digest}"


def overall_confidence(canonical: dict[str, Any], evidences: list[Evidence]) -> float:
    field_presence = [
        bool(canonical.get("full_name")),
        bool(canonical.get("emails")),
        bool(canonical.get("phones")),
        bool(canonical.get("headline")),
        bool(canonical.get("skills")),
        bool(canonical.get("experience")),
    ]
    completeness = sum(field_presence) / len(field_presence)
    evidence_strength = sum(score(evidence) for evidence in evidences) / max(len(evidences), 1)
    source_diversity = min(len({evidence.source.split(":", 1)[0] for evidence in evidences}) / 3, 1)
    return (0.45 * completeness) + (0.40 * evidence_strength) + (0.15 * source_diversity)
