from __future__ import annotations

import re
from datetime import datetime
from typing import Any


EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
URL_RE = re.compile(r"https?://[^\s,)>\]]+", re.IGNORECASE)

COUNTRY_ALIASES = {
    "india": "IN",
    "in": "IN",
    "united states": "US",
    "usa": "US",
    "us": "US",
    "u.s.": "US",
    "canada": "CA",
    "ca": "CA",
    "united kingdom": "GB",
    "uk": "GB",
    "gb": "GB",
}

SKILL_ALIASES = {
    "py": "Python",
    "python3": "Python",
    "python": "Python",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "ts": "TypeScript",
    "react.js": "React",
    "reactjs": "React",
    "react": "React",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "node": "Node.js",
    "graphql": "GraphQL",
    "graph ql": "GraphQL",
    "sql": "SQL",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "llm": "LLMs",
    "llms": "LLMs",
    "nlp": "NLP",
    "aws": "AWS",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
}


def clean_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    text = re.sub(r"\s+", " ", text)
    return text or None


def normalize_email(value: Any) -> str | None:
    text = clean_string(value)
    if not text:
        return None
    match = EMAIL_RE.search(text)
    return match.group(0).lower() if match else None


def normalize_phone(value: Any, default_country: str = "US") -> str | None:
    text = clean_string(value)
    if not text:
        return None
    starts_plus = text.startswith("+")
    digits = re.sub(r"\D", "", text)
    if not digits or len(digits) < 10:
        return None
    if starts_plus:
        return "+" + digits
    if default_country.upper() == "US" and len(digits) == 10:
        return "+1" + digits
    if default_country.upper() == "US" and len(digits) == 11 and digits.startswith("1"):
        return "+" + digits
    if len(digits) >= 11:
        return "+" + digits
    return None


def normalize_country(value: Any) -> str | None:
    text = clean_string(value)
    if not text:
        return None
    lowered = text.lower().strip()
    if lowered in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[lowered]
    if len(text) == 2 and text.isalpha():
        return text.upper()
    return None


def normalize_location(value: Any) -> dict[str, str | None] | None:
    if isinstance(value, dict):
        city = clean_string(value.get("city"))
        region = clean_string(value.get("region") or value.get("state"))
        country = normalize_country(value.get("country"))
        if city or region or country:
            return {"city": city, "region": region, "country": country}
        return None
    text = clean_string(value)
    if not text:
        return None
    parts = [p.strip() for p in text.split(",") if p.strip()]
    city = parts[0] if parts else None
    region = parts[1] if len(parts) > 1 else None
    country = normalize_country(parts[-1]) if len(parts) > 1 else None
    return {"city": city, "region": region, "country": country}


def canonical_skill(value: Any) -> str | None:
    text = clean_string(value)
    if not text:
        return None
    normalized_key = re.sub(r"\s+", " ", text.replace("_", " ").strip().lower())
    if normalized_key in SKILL_ALIASES:
        return SKILL_ALIASES[normalized_key]
    if len(text) <= 4 and text.isupper():
        return text
    return " ".join(part.capitalize() if not part.isupper() else part for part in text.split())


def normalize_date(value: Any) -> str | None:
    text = clean_string(value)
    if not text:
        return None
    lowered = text.lower()
    if lowered in {"present", "current", "now"}:
        return None
    patterns = [
        "%Y-%m",
        "%Y/%m",
        "%m/%Y",
        "%b %Y",
        "%B %Y",
        "%Y",
    ]
    for pattern in patterns:
        try:
            parsed = datetime.strptime(text, pattern)
            return f"{parsed.year:04d}-{parsed.month:02d}"
        except ValueError:
            pass
    year_match = re.search(r"\b(19|20)\d{2}\b", text)
    if year_match:
        return f"{year_match.group(0)}-01"
    return None


def normalize_link(value: Any) -> str | None:
    text = clean_string(value)
    if not text:
        return None
    text = text.rstrip(".,")
    if text.startswith("www."):
        text = "https://" + text
    if not text.startswith(("http://", "https://")):
        return None
    return text


def link_kind(url: str) -> str:
    lowered = url.lower()
    if "linkedin.com" in lowered:
        return "linkedin"
    if "github.com" in lowered:
        return "github"
    if "portfolio" in lowered or "vercel.app" in lowered or "netlify.app" in lowered:
        return "portfolio"
    return "other"


def split_items(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        result: list[str] = []
        for item in value:
            result.extend(split_items(item))
        return result
    text = clean_string(value)
    if not text:
        return []
    return [part.strip(" -;") for part in re.split(r"[,;/|]", text) if part.strip(" -;")]

