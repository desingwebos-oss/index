"""Endpoints del Catálogo SAT (CFDI 4.0) y sugerencias por categoría."""

from fastapi import APIRouter, Depends, Query

from app.config import Settings, get_settings
from app.security import AuthUser, get_current_user
from app.supabase_client import SupabaseClient

router = APIRouter(prefix="/api/sat", tags=["Catálogo SAT CFDI 4.0"])


@router.get("/categorias")
async def get_internal_categories(
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    rows = await sb.select(
        "sat_categorias_internas",
        params={
            "select": "id,nombre,clave_prod_serv_sugerida,clave_unidad_sugerida,descripcion",
            "order": "nombre.asc",
        },
        bearer_token=user.access_token,
        use_service_role=False,
    )
    return {"items": rows}


@router.get("/productos")
async def search_sat_products(
    q: str = Query(default="", max_length=80),
    categoria: str = Query(default="", max_length=80),
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    params = {
        "select": "clave,descripcion,palabras_similares,categoria_interna,uso_frecuente",
        "order": "uso_frecuente.desc,clave.asc",
        "limit": "30",
    }
    clean = q.strip()
    if clean:
        params["or"] = (
            f"(clave.ilike.*{clean}*,descripcion.ilike.*{clean}*,"
            f"palabras_similares.ilike.*{clean}*,categoria_interna.ilike.*{clean}*)"
        )
    elif categoria.strip():
        params["categoria_interna"] = f"eq.{categoria.strip()}"

    rows = await sb.select(
        "sat_clave_prod_serv",
        params=params,
        bearer_token=user.access_token,
        use_service_role=False,
    )
    return {"items": rows}


@router.get("/unidades")
async def search_sat_units(
    q: str = Query(default="", max_length=40),
    user: AuthUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    sb = SupabaseClient(settings)
    params = {
        "select": "clave,nombre,descripcion,simbolo,uso_frecuente",
        "order": "uso_frecuente.desc,clave.asc",
        "limit": "30",
    }
    clean = q.strip()
    if clean:
        params["or"] = f"(clave.ilike.*{clean}*,nombre.ilike.*{clean}*,descripcion.ilike.*{clean}*)"

    rows = await sb.select(
        "sat_clave_unidad",
        params=params,
        bearer_token=user.access_token,
        use_service_role=False,
    )
    return {"items": rows}
