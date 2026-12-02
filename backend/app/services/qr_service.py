"""Generación de códigos QR y etiquetas imprimibles para inventario."""

from io import BytesIO
from pathlib import Path
from typing import Dict, Optional

import qrcode
from PIL import Image, ImageDraw, ImageFont


def _load_label_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        Path(__file__).resolve().parents[2] / "assets" / "fonts" / "DejaVuSans.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
    ]
    for path in candidates:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def generate_qr_png(qr_token: str, box_size: int = 8) -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=2,
    )
    qr.add_data(qr_token)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGB")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_printable_label_png(product: Dict) -> bytes:
    """Genera etiqueta lista para impresora térmica o PDF (620x280 px) con UTF-8."""
    width, height = 640, 280
    canvas = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(canvas)

    # Marco limpio
    draw.rectangle([(4, 4), (width - 5, height - 5)], outline="#CBD5E1", width=2)
    draw.rectangle([(4, 4), (width - 5, 44)], fill="#0F172A")

    font_header = _load_label_font(18)
    font_title = _load_label_font(22)
    font_body = _load_label_font(17)
    font_small = _load_label_font(14)

    draw.text((18, 13), "NEXUSERP SAT — ETIQUETA DE INVENTARIO", fill="#F8FAFC", font=font_header)

    qr_bytes = generate_qr_png(product["qr_token"], box_size=6)
    qr_img = Image.open(BytesIO(qr_bytes)).resize((196, 196), Image.Resampling.NEAREST)
    canvas.paste(qr_img, (18, 60))

    x_text = 234
    nombre = (product.get("nombre") or "Producto")[:34]
    sku = product.get("sku", "")
    sat_code = f"SAT: {product.get('clave_prod_serv', '')} | Unidad: {product.get('clave_unidad', '')}"
    ubicacion = f"Ubicación: {product.get('ubicacion', 'General')}"
    precio = f"Precio Venta: ${float(product.get('precio_venta') or 0):,.2f} MXN"
    token_line = f"QR ID: {product.get('qr_token', '')}"

    draw.text((x_text, 64), nombre, fill="#0F172A", font=font_title)
    draw.text((x_text, 102), f"SKU: {sku}", fill="#1E293B", font=font_body)
    draw.text((x_text, 132), sat_code, fill="#334155", font=font_small)
    draw.text((x_text, 160), ubicacion, fill="#334155", font=font_small)
    draw.text((x_text, 192), precio, fill="#0369A1", font=font_body)
    draw.text((x_text, 232), token_line, fill="#64748B", font=font_small)

    buf = BytesIO()
    canvas.save(buf, format="PNG", dpi=(300, 300))
    return buf.getvalue()
