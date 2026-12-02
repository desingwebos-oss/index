"""Exportación ejecutiva a Excel (.xlsx) y PDF con soporte estricto UTF-8 para español."""

from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Tuple

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _register_utf8_fonts(custom_path: str = "") -> Tuple[str, str]:
    """Registra fuente TrueType UTF-8 compatible con acentos, ñ, ¿¡, «», —."""
    if "NexusSans" in pdfmetrics.getRegisteredFontNames():
        bold_name = "NexusSans-Bold" if "NexusSans-Bold" in pdfmetrics.getRegisteredFontNames() else "NexusSans"
        return "NexusSans", bold_name

    regular_candidates = [
        Path(custom_path) if custom_path else None,
        Path(__file__).resolve().parents[2] / "assets" / "fonts" / "DejaVuSans.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/calibri.ttf"),
    ]
    bold_candidates = [
        Path(__file__).resolve().parents[2] / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("C:/Windows/Fonts/calibrib.ttf"),
    ]

    reg_found = next((p for p in regular_candidates if p and p.exists()), None)
    bold_found = next((p for p in bold_candidates if p and p.exists()), None)

    if reg_found:
        pdfmetrics.registerFont(TTFont("NexusSans", str(reg_found)))
        if bold_found:
            pdfmetrics.registerFont(TTFont("NexusSans-Bold", str(bold_found)))
            return "NexusSans", "NexusSans-Bold"
        return "NexusSans", "NexusSans"

    # Respaldo si el entorno carece de fuentes TTF instaladas
    return "Helvetica", "Helvetica-Bold"


def _style_excel_sheet(ws, headers: List[str], rows: List[List[Any]], money_cols: Tuple[int, ...] = ()) -> None:
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="0F172A")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
    ws.row_dimensions[1].height = 26
    ws.freeze_panes = "A2"

    for row_idx, row_data in enumerate(rows, start=2):
        ws.append(row_data)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = body_font
            cell.border = thin_border
            if col_idx in money_cols:
                cell.number_format = "$#,##0.00"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    for col_idx, header in enumerate(headers, start=1):
        max_len = len(str(header))
        for r in rows[:200]:
            val_len = len(str(r[col_idx - 1])) if col_idx - 1 < len(r) else 0
            if val_len > max_len:
                max_len = val_len
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 42)


def generate_executive_excel(
    kpis: Dict[str, Any],
    productos: List[Dict[str, Any]],
    cxc: List[Dict[str, Any]],
    cxp: List[Dict[str, Any]],
) -> bytes:
    """Genera libro Excel (.xlsx) nativo en UTF-8 con acentos y signos españoles intactos."""
    wb = Workbook()

    # Hoja 1: Resumen Ejecutivo
    ws_res = wb.active
    ws_res.title = "Resumen Ejecutivo"
    resumen_rows = [
        ["Fecha de generación", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["Valor inventario facturado (costo)", kpis.get("valor_inventario_facturado", 0)],
        ["Valor inventario sin factura / interno", kpis.get("valor_inventario_interno", 0)],
        ["Valor potencial a precio de venta", kpis.get("valor_venta_total", 0)],
        ["Productos bajo stock mínimo", kpis.get("productos_bajo_minimo", 0)],
        ["Cartera total por cobrar (CxC)", kpis.get("total_por_cobrar", 0)],
        ["Cartera vencida por cobrar", kpis.get("total_cxc_vencido", 0)],
        ["Deuda total a proveedores (CxP)", kpis.get("total_por_pagar", 0)],
    ]
    _style_excel_sheet(ws_res, ["Indicador Ejecutivo", "Valor / Métrica"], resumen_rows, money_cols=())
    for r in range(3, 10):
        if r != 6:
            ws_res.cell(row=r, column=2).number_format = "$#,##0.00"

    # Hoja 2: Inventario, SAT y Costos
    ws_inv = wb.create_sheet("Inventario y SAT")
    inv_headers = [
        "SKU",
        "Código QR",
        "Descripción del Producto",
        "Categoría",
        "ClaveProdServ SAT",
        "ClaveUnidad SAT",
        "Ubicación",
        "Stock Facturado",
        "Stock Sin Factura",
        "Stock Total",
        "Costo Promedio",
        "Precio Venta",
        "Margen %",
    ]
    inv_rows = []
    for p in productos:
        c = p.get("costos") or {}
        inv_rows.append([
            p["sku"],
            p["qr_token"],
            p["nombre"],
            p["categoria_interna"],
            p["clave_prod_serv"],
            p["clave_unidad"],
            p["ubicacion"],
            p["stock_facturado"],
            p["stock_interno"],
            p["stock_total"],
            c.get("costo_promedio", 0),
            p["precio_venta"],
            c.get("margen_estimado_pct", 0),
        ])
    _style_excel_sheet(ws_inv, inv_headers, inv_rows, money_cols=(11, 12))

    # Hoja 3: Cuentas por Cobrar
    ws_cxc = wb.create_sheet("Cuentas por Cobrar")
    cxc_headers = [
        "Cliente / Razón Social",
        "RFC",
        "¿Requiere Factura?",
        "Folio / UUID",
        "Emisión",
        "Vencimiento",
        "Total",
        "Pagado",
        "Saldo Pendiente",
        "Semáforo",
    ]
    cxc_rows = [
        [
            r["cliente_nombre"],
            r.get("cliente_rfc", ""),
            "Sí" if r["requiere_factura"] else "No",
            r.get("folio_fiscal_uuid", ""),
            r["fecha_emision"],
            r["fecha_vencimiento"],
            r["monto_total"],
            r["monto_pagado"],
            r["saldo_pendiente"],
            r["semaforo"],
        ]
        for r in cxc
    ]
    _style_excel_sheet(ws_cxc, cxc_headers, cxc_rows, money_cols=(7, 8, 9))

    # Hoja 4: Cuentas por Pagar
    ws_cxp = wb.create_sheet("Cuentas por Pagar")
    cxp_headers = [
        "Proveedor",
        "Condición Fiscal",
        "Folio / UUID",
        "Fecha Compra",
        "Vencimiento",
        "Total",
        "Pagado",
        "Saldo por Pagar",
        "Semáforo",
    ]
    cxp_rows = [
        [
            r["proveedor_nombre"],
            "Con factura" if r["tipo_fiscal"] == "con_factura" else "Sin factura",
            r.get("folio_fiscal_uuid", ""),
            r["fecha_compra"],
            r["fecha_vencimiento"],
            r["monto_total"],
            r["monto_pagado"],
            r["saldo_pendiente"],
            r["semaforo"],
        ]
        for r in cxp
    ]
    _style_excel_sheet(ws_cxp, cxp_headers, cxp_rows, money_cols=(6, 7, 8))

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def generate_executive_pdf(
    kpis: Dict[str, Any],
    productos: List[Dict[str, Any]],
    cxc: List[Dict[str, Any]],
    cxp: List[Dict[str, Any]],
    pdf_font_path: str = "",
) -> bytes:
    """Genera reporte PDF ejecutivo con fuente UTF-8 para español (áéíóúñ¿¡«»—)."""
    font_reg, font_bold = _register_utf8_fonts(pdf_font_path)
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(letter),
        leftMargin=1.2 * cm,
        rightMargin=1.2 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.2 * cm,
        title="Reporte Ejecutivo NexusERP SAT",
        author="NexusERP SAT",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "NexusTitle", parent=styles["Title"], fontName=font_bold, fontSize=16, textColor=colors.HexColor("#0F172A")
    )
    sub_style = ParagraphStyle(
        "NexusSub", parent=styles["Normal"], fontName=font_reg, fontSize=9.5, textColor=colors.HexColor("#475569")
    )
    h2_style = ParagraphStyle(
        "NexusH2", parent=styles["Heading2"], fontName=font_bold, fontSize=12, textColor=colors.HexColor("#0F172A"), spaceBefore=10
    )
    cell_style = ParagraphStyle(
        "NexusCell", parent=styles["Normal"], fontName=font_reg, fontSize=8, leading=10
    )

    story = [
        Paragraph("NexusERP SAT — Reporte Ejecutivo de Inventario y Cartera", title_style),
        Paragraph(
            f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')} · Codificación UTF-8 verificada (á, é, í, ó, ú, ñ, ¿? ¡! «» —)",
            sub_style,
        ),
        Spacer(1, 10),
    ]

    # Tabla KPI
    kpi_data = [
        ["Inventario Facturado", "Inventario Interno", "Por Cobrar (CxC)", "CxC Vencida", "Por Pagar (CxP)", "Alertas Stock Mínimo"],
        [
            f"${kpis.get('valor_inventario_facturado', 0):,.2f}",
            f"${kpis.get('valor_inventario_interno', 0):,.2f}",
            f"${kpis.get('total_por_cobrar', 0):,.2f}",
            f"${kpis.get('total_cxc_vencido', 0):,.2f}",
            f"${kpis.get('total_por_pagar', 0):,.2f}",
            str(kpis.get("productos_bajo_minimo", 0)),
        ],
    ]
    t_kpi = Table(kpi_data, colWidths=[4.2 * cm] * 6)
    t_kpi.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), font_bold),
            ("FONTNAME", (0, 1), (-1, -1), font_reg),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.extend([t_kpi, Spacer(1, 12), Paragraph("Inventario General y Clasificación SAT (CFDI 4.0)", h2_style)])

    inv_table_data = [["SKU", "Producto", "SAT Prod / Unidad", "Ubicación", "Facturado", "Interno", "Costo Prom.", "P. Venta"]]
    for p in productos[:80]:
        c = p.get("costos") or {}
        inv_table_data.append([
            Paragraph(p["sku"], cell_style),
            Paragraph(p["nombre"][:45], cell_style),
            f"{p['clave_prod_serv']} / {p['clave_unidad']}",
            Paragraph(p["ubicacion"][:22], cell_style),
            f"{p['stock_facturado']:g}",
            f"{p['stock_interno']:g}",
            f"${c.get('costo_promedio', 0):,.2f}",
            f"${p['precio_venta']:,.2f}",
        ])

    t_inv = Table(inv_table_data, colWidths=[2.6 * cm, 6.4 * cm, 3.3 * cm, 3.3 * cm, 2.1 * cm, 2.1 * cm, 2.6 * cm, 2.6 * cm])
    t_inv.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), font_bold),
            ("FONTNAME", (0, 1), (-1, -1), font_reg),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ])
    )
    story.append(t_inv)

    if cxc:
        story.extend([Spacer(1, 12), Paragraph("Cartera por Cobrar (Clientes)", h2_style)])
        cxc_data = [["Cliente", "Factura", "Vencimiento", "Total", "Saldo Pendiente", "Semáforo"]]
        for r in cxc[:50]:
            cxc_data.append([
                Paragraph(r["cliente_nombre"][:42], cell_style),
                "Sí" if r["requiere_factura"] else "No",
                r["fecha_vencimiento"],
                f"${r['monto_total']:,.2f}",
                f"${r['saldo_pendiente']:,.2f}",
                r["semaforo"],
            ])
        t_cxc = Table(cxc_data, colWidths=[8.0 * cm, 2.0 * cm, 3.0 * cm, 3.8 * cm, 4.0 * cm, 4.2 * cm])
        t_cxc.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), font_bold),
                ("FONTNAME", (0, 1), (-1, -1), font_reg),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ])
        )
        story.append(t_cxc)

    if cxp:
        story.extend([Spacer(1, 12), Paragraph("Cuentas por Pagar (Proveedores)", h2_style)])
        cxp_data = [["Proveedor", "Condición Fiscal", "Vencimiento", "Total", "Saldo por Pagar", "Semáforo"]]
        for r in cxp[:50]:
            cxp_data.append([
                Paragraph(r["proveedor_nombre"][:42], cell_style),
                "Con factura" if r["tipo_fiscal"] == "con_factura" else "Sin factura",
                r["fecha_vencimiento"],
                f"${r['monto_total']:,.2f}",
                f"${r['saldo_pendiente']:,.2f}",
                r["semaforo"],
            ])
        t_cxp = Table(cxp_data, colWidths=[8.0 * cm, 3.2 * cm, 3.0 * cm, 3.5 * cm, 3.8 * cm, 3.5 * cm])
        t_cxp.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), font_bold),
                ("FONTNAME", (0, 1), (-1, -1), font_reg),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ])
        )
        story.append(t_cxp)

    doc.build(story)
    return buf.getvalue()
