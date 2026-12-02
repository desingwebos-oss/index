"""Panel de Administrador: KPIs financieros y exportación UTF-8 a Excel y PDF."""

from datetime import datetime
from typing import Any, Dict, List
from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.config import Settings, get_settings
from app.security import AuthUser, require_roles
from app.services import credit_service, export_service, inventory_service
from app.supabase_client import SupabaseClient

router = APIRouter(prefix="/api/admin", tags=["Panel Ejecutivo y Exportaciones"])


async def _build_dashboard_data(sb: SupabaseClient, user: AuthUser) -> Dict[str, Any]:
    productos = await inventory_service.list_products(sb, user, query="", limit=500)
    cxc = await credit_service.listar_cuentas_por_cobrar(sb)
    cxp = await credit_service.listar_cuentas_por_pagar(sb)

    valor_facturado = 0.0
    valor_interno = 0.0
    valor_venta_total = 0.0
    bajo_minimo: List[Dict[str, Any]] = []

    for p in productos:
        costo_prom = float((p.get("costos") or {}).get("costo_promedio") or 0)
        valor_facturado += p["stock_facturado"] * costo_prom
        valor_interno += p["stock_interno"] * costo_prom
        valor_venta_total += p["stock_total"] * p["precio_venta"]
        if p["bajo_minimo"]:
            bajo_minimo.append({
                "id": p["id"],
                "sku": p["sku"],
                "nombre": p["nombre"],
                "stock_total": p["stock_total"],
                "stock_minimo": p["stock_minimo"],
            })

    total_cxc = sum(r["saldo_pendiente"] for r in cxc if r["saldo_pendiente"] > 0)
    total_cxc_vencido = sum(
        r["saldo_pendiente"] for r in cxc if r["saldo_pendiente"] > 0 and r["semaforo"] == "Vencido"
    )
    total_cxp = sum(r["saldo_pendiente"] for r in cxp if r["saldo_pendiente"] > 0)
    cxp_proximos = [
        r for r in cxp if r["saldo_pendiente"] > 0 and r["semaforo"] in ("Por vencer", "Vencido")
    ]

    kpis = {
        "valor_inventario_facturado": round(valor_facturado, 2),
        "valor_inventario_interno": round(valor_interno, 2),
        "valor_venta_total": round(valor_venta_total, 2),
        "total_productos": len(productos),
        "productos_bajo_minimo": len(bajo_minimo),
        "total_por_cobrar": round(total_cxc, 2),
        "total_cxc_vencido": round(total_cxc_vencido, 2),
        "total_por_pagar": round(total_cxp, 2),
        "alertas_pagos_proveedores": len(cxp_proximos),
    }
    return {
        "kpis": kpis,
        "alertas_stock": bajo_minimo[:20],
        "alertas_proveedores": cxp_proximos[:20],
        "productos": productos,
        "cxc": cxc,
        "cxp": cxp,
    }


async def _log_export_audit(sb: SupabaseClient, user: AuthUser, formato: str) -> None:
    await sb.insert(
        "auditoria_accesos",
        payload={
            "usuario_id": user.user_id,
            "accion": f"EXPORT_{formato}",
            "entidad": "REPORTE_EJECUTIVO",
            "detalle": {"rol": user.role, "timestamp": datetime.utcnow().isoformat()},
        },
        use_service_role=True,
    )


@router.get("/dashboard")
async def get_admin_dashboard(
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    data = await _build_dashboard_data(sb, user)
    return {
        "kpis": data["kpis"],
        "alertas_stock": data["alertas_stock"],
        "alertas_proveedores": data["alertas_proveedores"],
    }


@router.get("/export/excel")
async def export_excel_utf8(
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    data = await _build_dashboard_data(sb, user)
    xlsx_bytes = export_service.generate_executive_excel(
        data["kpis"], data["productos"], data["cxc"], data["cxp"]
    )
    await _log_export_audit(sb, user, "EXCEL")

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"NexusERP_Reporte_Ejecutivo_{stamp}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{filename}",
        },
    )


@router.get("/export/pdf")
async def export_pdf_utf8(
    user: AuthUser = Depends(require_roles("admin")),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    data = await _build_dashboard_data(sb, user)
    pdf_bytes = export_service.generate_executive_pdf(
        data["kpis"],
        data["productos"],
        data["cxc"],
        data["cxp"],
        pdf_font_path=settings.pdf_font_path,
    )
    await _log_export_audit(sb, user, "PDF")

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"NexusERP_Reporte_Ejecutivo_{stamp}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{filename}",
        },
    )
