from functools import lru_cache
from html import escape
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from .records import IST


@lru_cache(maxsize=1)
def body_font():
    for path in (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
    ):
        if path.is_file():
            pdfmetrics.registerFont(TTFont("ScamShield body", str(path)))
            return "ScamShield body"
    return "Helvetica"


def make_pdf(result, report_id, timestamp):
    output = BytesIO()
    document = SimpleDocTemplate(output, title="ScamShield AI · Scan report", author="ScamShield AI")
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#12496B")
    styles["BodyText"].splitLongWords = True
    styles["BodyText"].fontName = body_font()
    story = []

    def paragraph(text, style="BodyText"):
        story.extend([Paragraph(escape(str(text)).replace("\n", "<br/>"), styles[style]), Spacer(1, 8)])

    paragraph("ScamShield AI", "Title")
    paragraph("Digital scam assessment", "Heading2")
    paragraph(f"Report ID {report_id} · {timestamp.astimezone(IST):%d %b %Y, %H:%M IST}")
    paragraph(f"{result['risk_level'].title()} estimated risk · {result['risk_score']}/100")
    paragraph(f"Category: {result['category']}  |  Method: {result['model_status']}")
    paragraph(f"Rules: {result['rules_points']}/100  |  Model signal: {result['model_points']}/100")
    if result["model_version"]:
        paragraph(
            f"Model {result['model_version']} · {result['model_target']} estimate: {result['model_probability']:.1%}"
        )
    paragraph("Redacted submission", "Heading2")
    paragraph(result["preview"])
    paragraph("Warning indicators", "Heading2")
    if not result["indicators"]:
        paragraph("No configured warning indicators matched.")
    for item in result["indicators"]:
        paragraph(f"{item['name']} (+{item['points']}): {item['detail']}")
    if result["contributions"]:
        paragraph("Model explanation", "Heading2")
        paragraph(result["contribution_unit"])
        for item in result["contributions"]:
            paragraph(f"{item['feature']} · {item['direction']} ({item['effect']:+.4f})")
    paragraph("Recommended actions", "Heading2")
    for item in result["recommendations"]:
        paragraph(item)
    paragraph(result["advisory"])
    paragraph("Independent educational report. No official police, bank or government status.")
    document.build(story)
    output.seek(0)
    return output
