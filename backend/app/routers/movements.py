"""Endpoints de movimientos de inventario (entradas con/sin factura y salidas)."""

from fastapi import APIRouter, Depends, Query

from app.config import Settings, get_settings
from app.schemas import MovimientoCreate
from app.security import AuthUser, require_roles
from app.services import inventory_service
from app.supabase_client import SupabaseClient

router = APIRouter(prefix="/api/movements", tags=["Movimientos"])


@router.post("")
async def create_movement(
    payload: MovimientoCreate,
    user: AuthUser = Depends(require_roles("admin", "almacen_ventas")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    result = await inventory_service.register_movement(sb, user, payload)
    return {"ok": True, "resultado": result}


@router.get("")
async def list_movements(
    limit: int = Query(default=30, ge=1, le=200),
    user: AuthUser = Depends(require_roles("admin", "almacen_ventas")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    # Solo admin ve costo_unitario en historial; almacen_ventas solo ve sus movimientos recientes vía RLS
    fields = (
        "id,producto_id,tipo_movimiento,tipo_fiscal,cantidad,precio_unitario,"
        "folio_fiscal_uuid,serie_folio,requiere_factura_venta,alerta_fiscal,es_credito,notas,created_at,"
        "productos(sku,nombre)"
    )
    if user.role == "admin":
        fields += ",costo_unitario"

    rows = await sb.select(
        "movimientos_inventario",
        params={"select": fields, "order": "created_at.desc", "limit": str(limit)},
        bearer_token=user.access_token,
        use_service_role=False,
    )
    return {"items": rows}
