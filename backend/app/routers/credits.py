"""Endpoints de créditos: validación operativa y gestión admin de CxC / CxP."""

from datetime import date
from fastapi import APIRouter, Depends, Query, status

from app.config import Settings, get_settings
from app.schemas import (
    AbonoCreate,
    ClienteCreate,
    CuentaPorPagarManualCreate,
    ProveedorCreate,
)
from app.security import AuthUser, require_roles
from app.services import credit_service
from app.supabase_client import SupabaseClient

router = APIRouter(prefix="/api/credits", tags=["Créditos CxC y CxP"])


# ----------------------------------------------------------------------------
# Endpoints operativos mínimos (sin filtrar saldos ni carteras sensibles)
# ----------------------------------------------------------------------------
@router.get("/clientes/selector")
async def list_clients_minimal_selector(
    user: AuthUser = Depends(require_roles("admin", "almacen_ventas")),
    settings: Settings = Depends(get_settings),
):
    """Devuelve únicamente ID y nombre para el selector de ventas a crédito."""
    sb = SupabaseClient(settings)
    rows = await sb.select(
        "clientes",
        params={"select": "id,nombre_razon_social", "activo": "eq.true", "order": "nombre_razon_social.asc"},
        use_service_role=True,
    )
    return {"items": rows}


@router.get("/validar-venta")
async def validate_customer_credit_for_sale(
    cliente_id: str = Query(...),
    monto: float = Query(..., gt=0),
    user: AuthUser = Depends(require_roles("admin", "almacen_ventas")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    return await credit_service.validar_credito_cliente(sb, cliente_id, monto)


# ----------------------------------------------------------------------------
# Endpoints exclusivos de ADMINISTRADOR (Cuentas por Cobrar y Pagar)
# ----------------------------------------------------------------------------
@router.get("/clientes")
async def list_clients_admin(
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    rows = await sb.select(
        "clientes",
        params={"select": "*", "activo": "eq.true", "order": "nombre_razon_social.asc"},
        bearer_token=user.access_token,
        use_service_role=False,
    )
    return {"items": rows}


@router.post("/clientes", status_code=status.HTTP_201_CREATED)
async def create_client(
    payload: ClienteCreate,
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    created = await sb.insert(
        "clientes",
        payload=payload.model_dump(),
        bearer_token=user.access_token,
        use_service_role=False,
    )
    return {"cliente": created[0]}


@router.get("/proveedores")
async def list_suppliers_admin(
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    rows = await sb.select(
        "proveedores",
        params={"select": "*", "activo": "eq.true", "order": "nombre_razon_social.asc"},
        bearer_token=user.access_token,
        use_service_role=False,
    )
    return {"items": rows}


@router.post("/proveedores", status_code=status.HTTP_201_CREATED)
async def create_supplier(
    payload: ProveedorCreate,
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    created = await sb.insert(
        "proveedores",
        payload=payload.model_dump(),
        bearer_token=user.access_token,
        use_service_role=False,
    )
    return {"proveedor": created[0]}


@router.get("/cxc")
async def list_accounts_receivable(
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    items = await credit_service.listar_cuentas_por_cobrar(sb)
    return {"items": items}


@router.post("/cxc/{cuenta_id}/abono")
async def register_cxc_payment(
    cuenta_id: str,
    payload: AbonoCreate,
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    res = await sb.rpc(
        "rpc_registrar_abono_cxc",
        payload={
            "p_cuenta_id": cuenta_id,
            "p_monto": payload.monto,
            "p_metodo_pago": payload.metodo_pago,
            "p_referencia": payload.referencia,
            "p_usuario_id": user.user_id,
        },
        use_service_role=True,
    )
    return {"ok": True, "resultado": res}


@router.get("/cxp")
async def list_accounts_payable(
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    items = await credit_service.listar_cuentas_por_pagar(sb)
    return {"items": items}


@router.post("/cxp", status_code=status.HTTP_201_CREATED)
async def create_manual_cxp(
    payload: CuentaPorPagarManualCreate,
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    created = await sb.insert(
        "cuentas_por_pagar",
        payload={
            "proveedor_id": payload.proveedor_id,
            "tipo_fiscal": payload.tipo_fiscal,
            "folio_fiscal_uuid": payload.folio_fiscal_uuid.strip(),
            "monto_total": payload.monto_total,
            "fecha_compra": date.today().isoformat(),
            "fecha_vencimiento": payload.fecha_vencimiento.isoformat(),
            "created_by": user.user_id,
        },
        bearer_token=user.access_token,
        use_service_role=False,
    )
    # Actualizar saldo en proveedor
    provs = await sb.select(
        "proveedores",
        params={"id": f"eq.{payload.proveedor_id}", "select": "saldo_por_pagar"},
        use_service_role=True,
    )
    if provs:
        nuevo_saldo = float(provs[0]["saldo_por_pagar"]) + payload.monto_total
        await sb.update(
            "proveedores",
            filters={"id": f"eq.{payload.proveedor_id}"},
            payload={"saldo_por_pagar": nuevo_saldo},
            use_service_role=True,
        )
    return {"cuenta": created[0]}


@router.post("/cxp/{cuenta_id}/abono")
async def register_cxp_payment(
    cuenta_id: str,
    payload: AbonoCreate,
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    res = await sb.rpc(
        "rpc_registrar_abono_cxp",
        payload={
            "p_cuenta_id": cuenta_id,
            "p_monto": payload.monto,
            "p_metodo_pago": payload.metodo_pago,
            "p_referencia": payload.referencia,
            "p_usuario_id": user.user_id,
        },
        use_service_role=True,
    )
    return {"ok": True, "resultado": res}
