"""Endpoints para generar códigos QR y etiquetas imprimibles."""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response

from app.config import Settings, get_settings
from app.security import AuthUser, get_current_user
from app.services import qr_service
from app.supabase_client import SupabaseClient

router = APIRouter(prefix="/api/qr", tags=["Etiquetas QR"])


async def _fetch_product_for_qr(sb: SupabaseClient, user: AuthUser, product_id: str):
    rows = await sb.select(
        "productos",
        params={
            "id": f"eq.{product_id}",
            "activo": "eq.true",
            "select": "id,sku,qr_token,nombre,clave_prod_serv,clave_unidad,precio_venta,ubicacion",
            "limit": "1",
        },
        bearer_token=user.access_token,
        use_service_role=False,
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado.")
    return rows[0]


@router.get("/{product_id}/image")
async def get_qr_image(
    product_id: str,
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    product = await _fetch_product_for_qr(sb, user, product_id)
    png_bytes = qr_service.generate_qr_png(product["qr_token"])
    return Response(content=png_bytes, media_type="image/png")


@router.get("/{product_id}/label")
async def get_printable_label(
    product_id: str,
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    product = await _fetch_product_for_qr(sb, user, product_id)
    png_bytes = qr_service.generate_printable_label_png(product)
    filename = f"etiqueta-{product['sku']}.png"
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )
