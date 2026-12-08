"""Print the shared management report with ReportLab."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from services.billing import SIMULATED
from services.estimate import usd
from services.optimization import POTENTIAL, gap_display
from services.reporting import ASSUMPTIONS, HISTORY, PERIOD, Report, estimate_rows, recommendation_rows

NAVY = colors.HexColor("#12324B")
TEAL = colors.HexColor("#11786C")
INK = colors.HexColor("#253747")
PALE = colors.HexColor("#EAF1F5")


def report_pdf(report: Report) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter, topMargin=53, bottomMargin=49, leftMargin=45, rightMargin=45,
        title=f"Cloud FinOps management report - {PERIOD}", author="Intelligent Cloud FinOps Platform",
    )
    styles = getSampleStyleSheet()
    styles["Title"].fontSize = 25
    styles["Title"].leading = 30
    styles["Title"].textColor = NAVY
    styles["Title"].alignment = 0
    styles["Heading1"].textColor = NAVY
    styles["Heading2"].textColor = TEAL
    styles["BodyText"].textColor = INK
    styles.add(ParagraphStyle("Cell", parent=styles["BodyText"], fontSize=8, leading=11, spaceBefore=0, spaceAfter=0))
    styles.add(ParagraphStyle("HeaderCell", parent=styles["Cell"], textColor=colors.white, fontName="Helvetica-Bold"))
    styles.add(ParagraphStyle("Detail", parent=styles["BodyText"], fontSize=9, leading=12, spaceBefore=3))
    story = []

    def paragraph(value, style="BodyText"):
        printable = str(value).translate(str.maketrans({"—": "-", "–": "-", "·": "|"}))
        return Paragraph(escape(printable), styles[style])

    def add(value, style="BodyText"):
        story.append(paragraph(value, style))

    def table(headers, rows, widths, padding=5):
        data = [[paragraph(value, "HeaderCell") for value in headers]]
        data.extend([paragraph(value, "Cell") for value in row] for row in rows)
        grid = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        grid.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), padding),
            ("BOTTOMPADDING", (0, 0), (-1, -1), padding),
        ]))
        story.extend((grid, Spacer(1, 6)))

    def money(amount):
        return f"${usd(amount):,.2f}"

    def footer(canvas, document):
        width, _ = letter
        canvas.setStrokeColor(PALE)
        canvas.line(45, 37, width - 45, 37)
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(45, 23, f"Cloud FinOps | {PERIOD} | USD")
        canvas.drawRightString(width - 45, 23, f"Page {document.page}")

    add("Cloud FinOps management report", "Title")
    add(f"Reporting month {PERIOD} | History {HISTORY} | Created {report.created.isoformat()} | USD")
    add(f"Historical data source: {SIMULATED}")
    add(POTENTIAL, "Heading2")
    table(("Financial measure", "Value", "Basis"), [
        (label, f"{usd(value):,.2f}%" if label.endswith("(%)") else money(value), basis)
        for label, value, basis in estimate_rows(report)
    ], (223, 94, 180))
    add("Financial targets", "Heading2")
    table(("Hypothetical target", "Required", "Remaining", "Result"), [
        (target.label, money(gap_display(target.required)), money(gap_display(target.remaining)),
         "Modeled met" if target.met else "Modeled shortfall")
        for target in (report.projection.target_a, report.projection.target_b)
    ], (228, 74, 74, 121))
    add("Key assumptions and limitations", "Heading2")
    for assumption in ASSUMPTIONS:
        add(assumption)

    story.append(PageBreak())
    add("Historical expenditure", "Heading1")
    add(f"{SIMULATED} | Reporting month {PERIOD}")
    add("Monthly spending trend", "Heading2")
    table(("Month", "Spending (USD)"), [(period, money(amount)) for period, amount in report.history.monthly],
          (302, 195), padding=2)
    for dimension, breakdown in report.history.breakdowns.items():
        add(f"November spending by {dimension}", "Heading2")
        table((dimension.title(), "Spending (USD)"), [(label, money(amount)) for label, amount in breakdown],
              (302, 195), padding=2)
    drivers = ", ".join(f"{label} ({money(amount)})" for label, amount in report.history.breakdowns["service"][:5])
    add(f"Top cost drivers: {drivers}")

    story.append(PageBreak())
    add("Optimization recommendations", "Heading1")
    add(POTENTIAL, "Heading2")
    add("The standalone estimates may overlap. Combined contributions reflect selected recommendations on adjusted costs.")
    details = recommendation_rows(report)
    if details:
        add(f"Recommendation data source: {details[0]['source']}.")
    table(("Scope / category", "Priority", "Selection", "Standalone", "Combined"), [
        (f"{row['resource']} / {row['category']}", row["priority"], row["selection"],
         f"${row['standalone_usd']}", f"${row['combined_contribution_usd']}") for row in details
    ], (207, 60, 72, 79, 79))
    for row in details:
        story.append(KeepTogether([
            paragraph(f"{row['category']} | {row['resource']}", "Heading2"),
            paragraph(f"{row['service']} | {row['department']} | {row['region']} | {row['configuration']}", "Detail"),
            paragraph(f"Scope {row['billed_quantity']} {row['unit']} | Baseline USD {row['baseline_usd']} | "
                      f"Standalone optimized USD {row['optimized_usd']} | {row['status']}", "Detail"),
            paragraph(f"Evidence: {row['evidence']}", "Detail"),
            paragraph(f"Action: {row['action']}", "Detail"),
            paragraph(f"Assumptions: {row['assumptions']}", "Detail"),
            paragraph(f"Risk: {row['risk']}", "Detail"),
            paragraph(f"{row['confidence']}. {row['decision']}", "Detail"),
        ]))

    reference_start = len(story)
    add("Floci pricing reference", "Heading1")
    add(report.pricing_status)
    add("The snapshot is an emulator catalog. The retrieved prices are separate from simulated spending and modeled savings.")
    if report.prices:
        table(("Configuration", "Region", "Pricing model", "Price / unit", "Source"), [
            (row["configuration"], row["region"], row["pricing_model"],
             f"{row['currency']} {row['rate']} / {row['unit']}", row["data_source"]) for row in report.prices
        ], (166, 59, 66, 105, 101))
    story[reference_start:] = [KeepTogether(story[reference_start:])]
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
