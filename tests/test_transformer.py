from __future__ import annotations

import unittest

from eightfold_transformer.merge import build_profiles
from eightfold_transformer.model import SourceCandidate
from eightfold_transformer.normalization import canonical_skill, normalize_phone
from eightfold_transformer.projection import project_profile


class TransformerTests(unittest.TestCase):
    def test_phone_and_skill_normalization(self) -> None:
        self.assertEqual(normalize_phone("(415) 555-0198"), "+14155550198")
        self.assertEqual(canonical_skill("python3"), "Python")
        self.assertEqual(canonical_skill("react.js"), "React")

    def test_conflict_resolution_prefers_reliable_source(self) -> None:
        csv = SourceCandidate("recruiter_csv:test.csv:row1")
        csv.add("full_name", "Dhruv A.", "csv_column", 0.92)
        csv.add("emails", ["dhruv@example.com"], "csv_column", 0.96)
        notes = SourceCandidate("notes:test.txt")
        notes.add("full_name", "Wrong Person", "label_regex", 0.70)
        notes.add("emails", ["dhruv@example.com"], "email_regex", 0.85)

        profile = build_profiles([csv, notes])[0]

        self.assertEqual(profile["full_name"], "Dhruv A.")
        self.assertEqual(profile["emails"], ["dhruv@example.com"])
        self.assertTrue(any(item["field"] == "full_name" for item in profile["provenance"]))

    def test_projection_renames_and_omits_provenance(self) -> None:
        candidate = SourceCandidate("recruiter_csv:test.csv:row1")
        candidate.add("full_name", "Dhruv Agrawal", "csv_column", 0.95)
        candidate.add("emails", ["dhruv@example.com"], "csv_column", 0.95)
        candidate.add("phones", ["415-555-0198"], "csv_column", 0.95)
        candidate.add("skills", ["py", "Graph QL"], "csv_column", 0.80)
        profile = build_profiles([candidate])[0]
        output = project_profile(
            profile,
            {
                "fields": [
                    {"path": "name", "from": "full_name", "type": "string", "required": True},
                    {"path": "primary_email", "from": "emails[0]", "type": "string"},
                    {"path": "skills", "from": "skills[].name", "type": "string[]"},
                ],
                "include_confidence": False,
                "include_provenance": False,
                "on_missing": "null",
            },
        )

        self.assertEqual(output["name"], "Dhruv Agrawal")
        self.assertEqual(output["primary_email"], "dhruv@example.com")
        self.assertEqual(output["skills"], ["GraphQL", "Python"])
        self.assertNotIn("provenance", output)
        self.assertNotIn("overall_confidence", output)

    def test_missing_required_field_errors(self) -> None:
        with self.assertRaises(ValueError):
            project_profile(
                {},
                {
                    "fields": [{"path": "full_name", "type": "string", "required": True}],
                    "on_missing": "error",
                },
            )


if __name__ == "__main__":
    unittest.main()
