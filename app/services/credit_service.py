"""Lógica de negocio de créditos: Cuentas por Cobrar, Cuentas por Pagar y semáforo."""

from datetime import date
from typing import Any, Dict, List

from app.supabase_client import SupabaseClient


def calcular_semaforo(fecha_vencimiento_str: str, saldo_pendiente: float) -> Dict[str, Any]:
    """Calcula estatus de vencimiento: Al corriente | Por vencer (<=5 días) | Vencido | Liquidado."""
    if saldo_pendiente <= 0:
        return {"semaforo": "Liquidado", "nivel": "ok", "dias_restantes": 0}

    vencimiento = date.fromisoformat(fecha_vencimiento_str)
    hoy = date.today()
    dias = (vencimiento - hoy).days

    if dias < 0:
        return {"semaforo": "Vencido", "nivel": "danger", "dias_restantes": dias}
    if dias <= 5:
        return {"semaforo": "Por vencer", "nivel": "warning", "dias_restantes": dias}
    return {"semaforo": "Al corriente", "nivel": "ok", "dias_restantes": dias}


async def validar_credito_cliente(
    sb: SupabaseClient, cliente_id: str, monto_venta: float
) -> Dict[str, Any]:
    """Valida límite y adeudos vencidos sin filtrar la cartera completa al operador."""
    clientes = await sb.select(
        "clientes",
        params={
            "id": f"eq.{cliente_id}",
            "activo": "eq.true",
            "select": "id,nombre_razon_social,limite_credito,saldo_pendiente,dias_plazo",
            "limit": "1",
        },
        use_service_role=True,
    )
    if not clientes:
        return {"aprobado": False, "motivo": "Cliente no encontrado o inactivo."}

    cli = clientes[0]
    limite = float(cli.get("limite_credito") or 0)
    saldo = float(cli.get("saldo_pendiente") or 0)

    vencidas = await sb.select(
        "cuentas_por_cobrar",
        params={
            "cliente_id": f"eq.{cliente_id}",
            "saldo_pendiente": "gt.0",
            "fecha_vencimiento": f"lt.{date.today().isoformat()}",
            "select": "id",
            "limit": "1",
        },
        use_service_role=True,
    )
    if vencidas:
        return {
            "aprobado": False,
            "motivo": f"El cliente {cli['nombre_razon_social']} presenta facturas vencidas.",
            "semaforo": "Vencido",
        }

    disponible = round(limite - saldo, 2)
    if monto_venta > disponible:
        return {
            "aprobado": False,
            "motivo": (
                f"Crédito insuficiente para {cli['nombre_razon_social']}. "
                f"Disponible: ${disponible:,.2f}, Solicitado: ${monto_venta:,.2f}."
            ),
            "disponible": disponible,
            "semaforo": "Límite excedido",
        }

    return {
        "aprobado": True,
        "motivo": "Crédito autorizado dentro de límite y plazo.",
        "dias_plazo": cli["dias_plazo"],
        "disponible_despues": round(disponible - monto_venta, 2),
        "semaforo": "Al corriente",
    }


async def listar_cuentas_por_cobrar(sb: SupabaseClient) -> List[Dict[str, Any]]:
    rows = await sb.select(
        "cuentas_por_cobrar",
        params={
            "select": (
                "id,cliente_id,monto_total,monto_pagado,saldo_pendiente,"
                "fecha_emision,fecha_vencimiento,requiere_factura,folio_fiscal_uuid,"
                "estado,clientes(nombre_razon_social,rfc,telefono)"
            ),
            "order": "fecha_vencimiento.asc",
            "limit": "300",
        },
        use_service_role=True,
    )
    enriched = []
    for row in rows:
        saldo = float(row.get("saldo_pendiente") or 0)
        sem = calcular_semaforo(row["fecha_vencimiento"], saldo)
        cliente_obj = row.get("clientes") or {}
        enriched.append(
            {
                "id": row["id"],
                "cliente_id": row["cliente_id"],
                "cliente_nombre": cliente_obj.get("nombre_razon_social", "Cliente"),
                "cliente_rfc": cliente_obj.get("rfc", ""),
                "monto_total": float(row["monto_total"]),
                "monto_pagado": float(row["monto_pagado"]),
                "saldo_pendiente": saldo,
                "fecha_emision": row["fecha_emision"],
                "fecha_vencimiento": row["fecha_vencimiento"],
                "requiere_factura": bool(row["requiere_factura"]),
                "folio_fiscal_uuid": row.get("folio_fiscal_uuid") or "",
                "estado": row["estado"],
                **sem,
            }
        )
    return enriched


async def listar_cuentas_por_pagar(sb: SupabaseClient) -> List[Dict[str, Any]]:
    rows = await sb.select(
        "cuentas_por_pagar",
        params={
            "select": (
                "id,proveedor_id,tipo_fiscal,folio_fiscal_uuid,monto_total,"
                "monto_pagado,saldo_pendiente,fecha_compra,fecha_vencimiento,"
                "estado,proveedores(nombre_razon_social,rfc)"
            ),
            "order": "fecha_vencimiento.asc",
            "limit": "300",
        },
        use_service_role=True,
    )
    enriched = []
    for row in rows:
        saldo = float(row.get("saldo_pendiente") or 0)
        sem = calcular_semaforo(row["fecha_vencimiento"], saldo)
        prov_obj = row.get("proveedores") or {}
        enriched.append(
            {
                "id": row["id"],
                "proveedor_id": row["proveedor_id"],
                "proveedor_nombre": prov_obj.get("nombre_razon_social", "Proveedor"),
                "tipo_fiscal": row["tipo_fiscal"],
                "folio_fiscal_uuid": row.get("folio_fiscal_uuid") or "",
                "monto_total": float(row["monto_total"]),
                "monto_pagado": float(row["monto_pagado"]),
                "saldo_pendiente": saldo,
                "fecha_compra": row["fecha_compra"],
                "fecha_vencimiento": row["fecha_vencimiento"],
                "estado": row["estado"],
                **sem,
            }
        )
    return enriched
