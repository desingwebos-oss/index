"""Endpoints de estado y perfil de sesión autenticada."""

from fastapi import APIRouter, Depends
from app.security import AuthUser, get_current_user

router = APIRouter(prefix="/api", tags=["Estado y Sesión"])


@router.get("/health")
async def health_check():
    return {"status": "ok", "service": "NexusERP SAT API"}


@router.get("/auth/me")
async def get_my_session_profile(user: AuthUser = Depends(get_current_user)):
    return {
        "user_id": user.user_id,
        "nombre_completo": user.nombre_completo,
        "rol": user.role,
        "correo": user.email,
        "telefono": user.phone,
    }
