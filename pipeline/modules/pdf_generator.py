"""
PDF generator module.
Produces a professional Technical Data Sheet (TDS) PDF from the
final product_data dict using ReportLab.
"""
import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

_BRAND_COLOR = colors.HexColor("#1a56db")
_LIGHT_GRAY = colors.HexColor("#f3f4f6")
_MID_GRAY = colors.HexColor("#6b7280")

_PAGE_W, _PAGE_H = A4
_MARGIN = 20 * mm


def generate_pdf(product_data: dict) -> bytes:
    """
    Build a TDS PDF from *product_data* and return the raw bytes.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=_MARGIN,
        rightMargin=_MARGIN,
        topMargin=_MARGIN,
        bottomMargin=_MARGIN,
    )
    styles = _build_styles()
    story = _build_story(product_data, styles)
    doc.build(story)
    return buffer.getvalue()


# ── Story builders ─────────────────────────────────────────────────────────────

def _build_story(data: dict, styles) -> list:
    story = []

    # Header
    product_name = (
        data.get("general_info", {}).get("product_name") or "Product"
    )
    story.append(Paragraph("TECHNICAL DATA SHEET", styles["tds_title"]))
    story.append(Paragraph(product_name.upper(), styles["product_name"]))
    story.append(HRFlowable(width="100%", thickness=2, color=_BRAND_COLOR))
    story.append(Spacer(1, 6 * mm))

    # General Information
    gi = data.get("general_info", {})
    certs = gi.get("certifications") or []
    if isinstance(certs, list):
        certs_str = ", ".join(certs) if certs else "—"
    else:
        certs_str = str(certs)

    _add_section(
        story,
        styles,
        "General Information",
        [
            ("Product Name", gi.get("product_name") or "—"),
            ("Brand", gi.get("brand") or "—"),
            ("Origin", gi.get("origin") or "—"),
            ("HS Code", gi.get("hs_code") or "—"),
            ("Certifications", certs_str),
        ],
    )

    # Technical Specifications
    ts = data.get("technical_specs", {})
    _add_section(
        story,
        styles,
        "Technical Specifications",
        [
            ("Ingredients / Composition", ts.get("ingredients") or "—"),
            ("Net Weight", ts.get("net_weight") or "—"),
            ("Dimensions", ts.get("dimensions") or "—"),
            ("Storage Conditions", ts.get("storage_conditions") or "—"),
        ],
    )

    # Logistics
    log = data.get("logistics", {})
    _add_section(
        story,
        styles,
        "Logistics & Packaging",
        [
            ("Packaging", log.get("packaging") or "—"),
            ("Units per Carton", log.get("units_per_carton") or "—"),
            ("Units per Pallet", log.get("units_per_pallet") or "—"),
        ],
    )

    # Pricing
    pr = data.get("pricing", {})
    _add_section(
        story,
        styles,
        "Pricing & Commercial Terms",
        [
            ("Price", pr.get("price") or "—"),
            ("Currency", pr.get("currency") or "—"),
            ("Incoterms", pr.get("incoterms") or "—"),
            ("MOQ", pr.get("MOQ") or "—"),
        ],
    )

    # Description
    desc = data.get("description", {})
    if desc.get("text"):
        story.append(Paragraph("Description", styles["section_title"]))
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(desc["text"], styles["body"]))

        features = desc.get("key_features") or []
        if features:
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph("Key Features", styles["sub_title"]))
            for feat in features:
                story.append(Paragraph(f"• {feat}", styles["body"]))

        if desc.get("marketing"):
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(f'"{desc["marketing"]}"', styles["marketing"]))

        story.append(Spacer(1, 4 * mm))

    # Contact
    contact = data.get("contacts", {})
    if contact.get("email"):
        _add_section(
            story,
            styles,
            "Contact",
            [("Email", contact["email"])],
        )

    # Footer
    story.append(HRFlowable(width="100%", thickness=1, color=_MID_GRAY))
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            f"Generated on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} "
            "by AI Product Data Sheet Generator",
            styles["footer"],
        )
    )

    # Missing-fields notice
    missing = data.get("metadata", {}).get("missing_fields", [])
    if missing:
        story.append(Spacer(1, 2 * mm))
        story.append(
            Paragraph(
                "⚠ The following fields could not be extracted: "
                + ", ".join(missing),
                styles["warning"],
            )
        )

    return story


def _add_section(story, styles, title: str, rows: list[tuple[str, str]]) -> None:
    story.append(Paragraph(title, styles["section_title"]))
    story.append(Spacer(1, 2 * mm))

    table_data = [[Paragraph(label, styles["cell_label"]), Paragraph(value, styles["cell_value"])]
                  for label, value in rows]

    col_w = (_PAGE_W - 2 * _MARGIN)
    tbl = Table(table_data, colWidths=[col_w * 0.35, col_w * 0.65])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), _LIGHT_GRAY),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 4 * mm))


# ── Styles ────────────────────────────────────────────────────────────────────

def _build_styles():
    base = getSampleStyleSheet()
    styles: dict[str, ParagraphStyle] = {}

    styles["tds_title"] = ParagraphStyle(
        "tds_title",
        parent=base["Normal"],
        fontSize=9,
        textColor=_MID_GRAY,
        spaceAfter=1 * mm,
    )
    styles["product_name"] = ParagraphStyle(
        "product_name",
        parent=base["Title"],
        fontSize=20,
        textColor=_BRAND_COLOR,
        spaceAfter=2 * mm,
    )
    styles["section_title"] = ParagraphStyle(
        "section_title",
        parent=base["Heading2"],
        fontSize=12,
        textColor=_BRAND_COLOR,
        spaceBefore=4 * mm,
        spaceAfter=0,
    )
    styles["sub_title"] = ParagraphStyle(
        "sub_title",
        parent=base["Heading3"],
        fontSize=10,
        textColor=colors.HexColor("#374151"),
        spaceBefore=2 * mm,
        spaceAfter=0,
    )
    styles["body"] = ParagraphStyle(
        "body",
        parent=base["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#374151"),
        leading=13,
    )
    styles["cell_label"] = ParagraphStyle(
        "cell_label",
        parent=base["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#374151"),
        fontName="Helvetica-Bold",
    )
    styles["cell_value"] = ParagraphStyle(
        "cell_value",
        parent=base["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#374151"),
    )
    styles["marketing"] = ParagraphStyle(
        "marketing",
        parent=base["Normal"],
        fontSize=10,
        textColor=_BRAND_COLOR,
        fontName="Helvetica-Oblique",
    )
    styles["footer"] = ParagraphStyle(
        "footer",
        parent=base["Normal"],
        fontSize=8,
        textColor=_MID_GRAY,
        alignment=1,
    )
    styles["warning"] = ParagraphStyle(
        "warning",
        parent=base["Normal"],
        fontSize=8,
        textColor=colors.HexColor("#b45309"),
    )
    return styles
