from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Evidence:
    field: str
    value: Any
    source: str
    method: str
    confidence: float


@dataclass
class SourceCandidate:
    source: str
    evidences: list[Evidence] = field(default_factory=list)

    def add(self, field_name: str, value: Any, method: str, confidence: float) -> None:
        if value is None:
            return
        if isinstance(value, str) and not value.strip():
            return
        if isinstance(value, list) and not value:
            return
        self.evidences.append(Evidence(field_name, value, self.source, method, confidence))

    def values(self, field_name: str) -> list[Any]:
        return [e.value for e in self.evidences if e.field == field_name]

