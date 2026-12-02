"""Endpoints de productos y búsqueda instantánea por código QR / SKU."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings, get_settings
from app.schemas import ProductoCreate
from app.security import AuthUser, get_current_user, require_roles
from app.services import inventory_service
from app.supabase_client import SupabaseClient

router = APIRouter(prefix="/api/products", tags=["Productos e Inventario"])


@router.get("")
async def list_products(
    q: str = Query(default="", max_length=80),
    limit: int = Query(default=40, ge=1, le=500),
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    items = await inventory_service.list_products(sb, user, query=q, limit=limit)
    return {"items": items, "count": len(items)}


@router.get("/scan/{code}")
async def scan_product_code(
    code: str,
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    product = await inventory_service.lookup_product_by_code(sb, user, code)
    if not product:
        return {"exists": False, "scanned_code": code.strip(), "product": None}
    return {"exists": True, "scanned_code": code.strip(), "product": product}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductoCreate,
    user: AuthUser = Depends(require_roles("admin", "almacen_ventas")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    if user.role != "admin" and payload.costo_inicial is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el administrador puede asignar costos reales.",
        )
    product = await inventory_service.create_product(sb, user, payload)
    return {"product": product}
