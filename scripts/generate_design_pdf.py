from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "pdf" / "Dhruv Agrawal_dhruvagrawal963@gmail.com_Eightfold.pdf"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=letter,
        rightMargin=0.48 * inch,
        leftMargin=0.48 * inch,
        topMargin=0.42 * inch,
        bottomMargin=0.38 * inch,
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle("Title", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=colors.HexColor("#174EA6"), spaceAfter=6)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=9.5, leading=11, textColor=colors.HexColor("#174EA6"), spaceBefore=3, spaceAfter=2)
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontName="Helvetica", fontSize=7.8, leading=9.4, spaceAfter=2)
    small = ParagraphStyle("Small", parent=body, fontSize=7.2, leading=8.4)
    story = [
        Paragraph("Eightfold Candidate Data Transformer - Technical Design", title),
        Paragraph("<b>Pipeline.</b> Detect sources -> extract evidence -> normalize values -> group identities -> merge conflicts -> compute confidence -> project runtime schema -> validate output. Parsers never decide winners; they emit field/value/source/method/confidence evidence. The merger is deterministic and explainable.", body),
        Paragraph("Canonical Schema And Normalization", h2),
        Paragraph("The internal record keeps candidate_id, full_name, emails, phones, location, links, headline, years_experience, skills, experience, education, provenance, and overall_confidence. Emails are lowercased, phones are E.164, countries are ISO-3166 alpha-2, dates are YYYY-MM, links are typed as linkedin/github/portfolio/other, and skill aliases such as python3, JS, react.js, graph ql, and postgres are mapped to canonical names.", body),
        Paragraph("Source Adapters", h2),
        Paragraph("Recruiter CSV and ATS JSON cover structured inputs. Notes and resume prose cover unstructured inputs, with optional PDF resume extraction when pypdf is installed. JSON accepts non-canonical source field names through explicit aliases. Free text extraction is conservative: regexes and section labels pull emails, phones, links, skills, roles, education, and years of experience; ambiguous text stays empty.", body),
        Paragraph("Merge And Conflict Policy", h2),
        Paragraph("Candidates are grouped by strongest available identity key: email, phone, explicit id, then normalized name. Scalars choose the highest score from extraction confidence times source reliability; ties break by value and source for repeatability. Lists dedupe normalized values and keep all reasonable evidence. Skills combine confidence across sources and retain contributing sources. Location is merged per subfield so a trusted ATS country can coexist with a CSV city.", body),
        Paragraph("Projection Config", h2),
        Paragraph("The config layer is separate from the canonical record. Each requested field has path, optional from, type, required, and normalize. Paths support emails[0] and skills[].name. include_confidence and include_provenance can hide or add metadata. on_missing is null, omit, or error. After projection, validation checks required fields and basic JSON types before returning output.", body),
        Paragraph("Confidence", h2),
        Paragraph("Per-field confidence is source reliability times extraction confidence. overall_confidence blends profile completeness, average evidence strength, and source diversity. This is intentionally simple enough to defend in a demo and stable enough to test.", body),
        Paragraph("Edge Cases", h2),
    ]
    edge_rows = [
        ["Case", "Handling"],
        ["Conflicting names/titles", "Pick best scored evidence and show provenance for the winner."],
        ["Missing or malformed source", "Skip empty values; no invented data. Missing policy decides null/omit/error."],
        ["Duplicate skills", "Canonicalize aliases, dedupe, combine confidence, keep source list."],
        ["Partial location", "Merge city/region/country independently."],
        ["Weak identity match", "Email/phone/id dominate; name-only is deterministic but would need review in production."],
    ]
    table = Table(edge_rows, colWidths=[1.55 * inch, 5.35 * inch])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8F0FE")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#174EA6")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.0),
                ("LEADING", (0, 0), (-1, -1), 8.2),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D3E6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.extend([table, Spacer(1, 5), Paragraph("<b>Deliberately out of scope under time pressure:</b> live GitHub/LinkedIn scraping, ML entity resolution, DOCX parsing, and human review workflows. The code is structured so those can be added as adapters without changing merge or projection semantics.", small)])
    doc.build(story)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
