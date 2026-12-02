"""Lógica de negocio de inventarios, control fiscal y validación de stock."""

from typing import Any, Dict, List, Optional
import uuid
from fastapi import HTTPException, status

from app.schemas import MovimientoCreate, ProductoCreate
from app.security import AuthUser
from app.supabase_client import SupabaseClient


def _enrich_product(row: Dict[str, Any], include_costs: bool) -> Dict[str, Any]:
    facturado = float(row.get("stock_facturado") or 0)
    interno = float(row.get("stock_interno") or 0)
    total = round(facturado + interno, 3)
    minimo = float(row.get("stock_minimo") or 0)
    item = {
        "id": row["id"],
        "sku": row["sku"],
        "qr_token": row["qr_token"],
        "nombre": row["nombre"],
        "descripcion": row.get("descripcion", ""),
        "categoria_interna": row.get("categoria_interna", "General"),
        "clave_prod_serv": row["clave_prod_serv"],
        "clave_unidad": row["clave_unidad"],
        "precio_venta": float(row.get("precio_venta") or 0),
        "ubicacion": row.get("ubicacion", ""),
        "stock_facturado": facturado,
        "stock_interno": interno,
        "stock_total": total,
        "stock_minimo": minimo,
        "bajo_minimo": total <= minimo,
    }
    if include_costs and "productos_costos" in row and row["productos_costos"]:
        costos = row["productos_costos"]
        if isinstance(costos, list):
            costos = costos[0] if costos else {}
        item["costos"] = {
            "ultimo_costo_facturado": float(costos.get("ultimo_costo_facturado") or 0),
            "ultimo_costo_interno": float(costos.get("ultimo_costo_interno") or 0),
            "costo_promedio": float(costos.get("costo_promedio") or 0),
            "margen_estimado_pct": float(costos.get("margen_estimado_pct") or 0),
        }
    return item


async def lookup_product_by_code(
    sb: SupabaseClient, user: AuthUser, code: str
) -> Optional[Dict[str, Any]]:
    clean = code.strip()
    if not clean:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código vacío.")

    select_fields = (
        "id,sku,qr_token,nombre,descripcion,categoria_interna,clave_prod_serv,"
        "clave_unidad,precio_venta,ubicacion,stock_facturado,stock_interno,stock_minimo"
    )
    if user.role == "admin":
        select_fields += ",productos_costos(ultimo_costo_facturado,ultimo_costo_interno,costo_promedio,margen_estimado_pct)"

    rows = await sb.select(
        "productos",
        params={
            "select": select_fields,
            "activo": "eq.true",
            "or": f"(qr_token.eq.{clean},sku.eq.{clean})",
            "limit": "1",
        },
        bearer_token=user.access_token,
        use_service_role=False,
    )
    if not rows:
        return None
    return _enrich_product(rows[0], include_costs=(user.role == "admin"))


async def list_products(
    sb: SupabaseClient, user: AuthUser, query: str = "", limit: int = 40
) -> List[Dict[str, Any]]:
    capped_limit = max(1, min(limit, 100 if user.role != "admin" else 500))
    select_fields = (
        "id,sku,qr_token,nombre,descripcion,categoria_interna,clave_prod_serv,"
        "clave_unidad,precio_venta,ubicacion,stock_facturado,stock_interno,stock_minimo"
    )
    if user.role == "admin":
        select_fields += ",productos_costos(ultimo_costo_facturado,ultimo_costo_interno,costo_promedio,margen_estimado_pct)"

    params: Dict[str, str] = {
        "select": select_fields,
        "activo": "eq.true",
        "order": "nombre.asc",
        "limit": str(capped_limit),
    }
    clean = query.strip()
    if clean:
        params["or"] = f"(nombre.ilike.*{clean}*,sku.ilike.*{clean}*,qr_token.ilike.*{clean}*)"

    rows = await sb.select(
        "productos",
        params=params,
        bearer_token=user.access_token,
        use_service_role=False,
    )
    return [_enrich_product(r, include_costs=(user.role == "admin")) for r in rows]


async def create_product(
    sb: SupabaseClient, user: AuthUser, data: ProductoCreate
) -> Dict[str, Any]:
    qr_token = (data.qr_token or f"NX-{uuid.uuid4().hex[:10].upper()}").strip()
    payload = {
        "sku": data.sku.strip().upper(),
        "qr_token": qr_token,
        "nombre": data.nombre.strip(),
        "descripcion": data.descripcion.strip(),
        "categoria_interna": data.categoria_interna.strip() or "General",
        "clave_prod_serv": data.clave_prod_serv.strip(),
        "clave_unidad": data.clave_unidad.strip().upper(),
        "precio_venta": data.precio_venta,
        "ubicacion": data.ubicacion.strip() or "Almacén General",
        "stock_minimo": data.stock_minimo,
        "created_by": user.user_id,
    }
    created = await sb.insert(
        "productos",
        payload=payload,
        bearer_token=user.access_token,
        use_service_role=False,
    )
    product = created[0]

    # Solo admin puede fijar costo inicial en productos_costos
    if user.role == "admin" and data.costo_inicial is not None:
        margen = (
            round(((data.precio_venta - data.costo_inicial) / data.precio_venta) * 100, 2)
            if data.precio_venta > 0
            else 0
        )
        await sb.insert(
            "productos_costos",
            payload={
                "producto_id": product["id"],
                "costo_promedio": data.costo_inicial,
                "ultimo_costo_facturado": data.costo_inicial,
                "margen_estimado_pct": margen,
            },
            use_service_role=True,
        )

    return _enrich_product(product, include_costs=(user.role == "admin"))


async def register_movement(
    sb: SupabaseClient, user: AuthUser, data: MovimientoCreate
) -> Dict[str, Any]:
    # Pre-validación fiscal preventiva antes de ejecutar RPC para dar alerta clara al operador
    if data.tipo_movimiento in ("salida_venta", "ajuste_negativo") and data.requiere_factura_venta:
        prod_rows = await sb.select(
            "productos",
            params={
                "id": f"eq.{data.producto_id}",
                "select": "id,nombre,stock_facturado,stock_interno",
                "limit": "1",
            },
            use_service_role=True,
        )
        if not prod_rows:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado.")
        prod = prod_rows[0]
        facturado = float(prod.get("stock_facturado") or 0)
        interno = float(prod.get("stock_interno") or 0)
        if facturado < data.cantidad and not data.forzar_venta_sin_factura:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "FISCAL_STOCK_ALERT",
                    "message": (
                        f"El cliente requiere factura, pero «{prod['nombre']}» solo tiene "
                        f"{facturado} pzas con factura y {interno} pzas sin factura."
                    ),
                    "stock_facturado": facturado,
                    "stock_interno": interno,
                    "cantidad_solicitada": data.cantidad,
                },
            )

    # Restringir edición manual de costo unitario en compras a roles autorizados
    costo_efectivo = data.costo_unitario
    if data.tipo_movimiento == "entrada_compra" and user.role != "admin" and data.es_credito:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el administrador puede autorizar compras a crédito con proveedores.",
        )

    rpc_payload = {
        "p_producto_id": data.producto_id,
        "p_tipo_movimiento": data.tipo_movimiento,
        "p_tipo_fiscal": data.tipo_fiscal,
        "p_cantidad": data.cantidad,
        "p_precio_unitario": data.precio_unitario,
        "p_costo_unitario": costo_efectivo,
        "p_folio_fiscal_uuid": data.folio_fiscal_uuid.strip(),
        "p_serie_folio": data.serie_folio.strip(),
        "p_requiere_factura_venta": data.requiere_factura_venta,
        "p_es_credito": data.es_credito,
        "p_cliente_id": data.cliente_id,
        "p_proveedor_id": data.proveedor_id,
        "p_usuario_id": user.user_id,
        "p_notas": data.notas.strip(),
        "p_forzar_venta_sin_factura": data.forzar_venta_sin_factura,
    }
    result = await sb.rpc("rpc_registrar_movimiento", payload=rpc_payload, use_service_role=True)
    return result
