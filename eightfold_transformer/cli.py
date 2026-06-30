from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .merge import build_profiles
from .projection import project_profile
from .sources import parse_ats_json, parse_notes, parse_recruiter_csv, parse_resume


ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Transform multi-source candidate data into canonical profiles.")
    parser.add_argument("--csv", action="append", default=[], help="Recruiter CSV file. Can be passed multiple times.")
    parser.add_argument("--ats-json", action="append", default=[], help="ATS JSON file. Can be passed multiple times.")
    parser.add_argument("--notes", action="append", default=[], help="Recruiter notes .txt file. Can be passed multiple times.")
    parser.add_argument("--resume", action="append", default=[], help="Resume .txt/.pdf file. Can be passed multiple times.")
    parser.add_argument("--config", default=str(ROOT / "configs" / "default.json"), help="Projection config JSON.")
    parser.add_argument("--out", default="-", help="Output JSON path, or '-' for stdout.")
    parser.add_argument("--canonical-only", action="store_true", help="Skip projection and emit internal canonical records.")
    args = parser.parse_args(argv)

    use_samples = not any([args.csv, args.ats_json, args.notes, args.resume])
    if use_samples:
        args.csv = [str(ROOT / "samples" / "recruiter_export.csv")]
        args.ats_json = [str(ROOT / "samples" / "ats_blob.json")]
        args.notes = [str(ROOT / "samples" / "recruiter_notes.txt")]
        args.resume = [str(ROOT / "samples" / "resume_dhruv.txt")]

    source_candidates = []
    for path in args.csv:
        source_candidates.extend(parse_recruiter_csv(Path(path)))
    for path in args.ats_json:
        source_candidates.extend(parse_ats_json(Path(path)))
    for path in args.notes:
        source_candidates.extend(parse_notes(Path(path)))
    for path in args.resume:
        source_candidates.extend(parse_resume(Path(path)))

    profiles = build_profiles(source_candidates)
    config: dict[str, Any] = {}
    if not args.canonical_only:
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        profiles = [project_profile(profile, config) for profile in profiles]

    payload: Any = profiles[0] if len(profiles) == 1 else {"profiles": profiles}
    rendered = json.dumps(payload, indent=2, sort_keys=False)
    if args.out == "-":
        print(rendered)
    else:
        output_path = Path(args.out)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered + "\n", encoding="utf-8")
        print(f"Wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

