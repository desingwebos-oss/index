"""Seguridad: validación de JWT de Supabase, RBAC por rol y Rate Limiting."""

from collections import defaultdict, deque
from dataclasses import dataclass
from threading import Lock
import time
from typing import Callable, Deque, Dict, Optional

import jwt
from jwt import PyJWKClient
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import Settings, get_settings
from app.supabase_client import SupabaseClient

bearer_scheme = HTTPBearer(auto_error=False)
_jwks_clients: Dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class AuthUser:
    user_id: str
    role: str
    email: Optional[str]
    phone: Optional[str]
    nombre_completo: str
    access_token: str


def _get_jwks_client(supabase_url: str) -> PyJWKClient:
    jwks_url = f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    if jwks_url not in _jwks_clients:
        _jwks_clients[jwks_url] = PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)
    return _jwks_clients[jwks_url]


async def _decode_supabase_jwt(token: str, settings: Settings, sb: SupabaseClient) -> Dict:
    """Valida JWT de Supabase con HS256 (secret), JWKS (ES256/RS256) o /auth/v1/user."""
    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg", "HS256")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token JWT malformado.") from exc

    # 1. Verificación local con Secret HS256
    if alg.startswith("HS") and settings.supabase_jwt_secret:
        try:
            return jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=[alg],
                audience="authenticated",
            )
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido o expirado.",
            ) from exc

    # 2. Verificación asimétrica vía JWKS de Supabase (ES256 / RS256)
    if alg.startswith(("ES", "RS")):
        try:
            jwks_client = _get_jwks_client(settings.supabase_url)
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            return jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                audience="authenticated",
            )
        except Exception:
            # Si JWKS falla por red temporal, validar con endpoint oficial /auth/v1/user
            pass

    # 3. Validación directa contra Supabase Auth
    user_data = await sb.verify_auth_user(token)
    return {"sub": user_data["id"], "email": user_data.get("email"), "phone": user_data.get("phone")}


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthUser:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Se requiere autenticación con sesión activa.",
        )

    token = credentials.credentials
    sb = SupabaseClient(settings)
    claims = await _decode_supabase_jwt(token, settings, sb)
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="JWT sin identificador de usuario.")

    # Consultar rol autoritativo en PostgreSQL (nunca confiar en claims editables del cliente)
    rows = await sb.select(
        "perfiles_usuarios",
        params={"id": f"eq.{user_id}", "select": "id,nombre_completo,correo,telefono,rol,activo"},
        use_service_role=True,
    )
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El usuario no cuenta con perfil operativo asignado.",
        )

    perfil = rows[0]
    if not perfil.get("activo", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta desactivada por el administrador.",
        )

    return AuthUser(
        user_id=user_id,
        role=perfil["rol"],
        email=perfil.get("correo") or claims.get("email"),
        phone=perfil.get("telefono") or claims.get("phone"),
        nombre_completo=perfil.get("nombre_completo") or "Usuario",
        access_token=token,
    )


def require_roles(*allowed_roles: str) -> Callable:
    async def _dependency(user: AuthUser = Depends(get_current_user)) -> AuthUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Acceso restringido. Se requiere rol: {', '.join(allowed_roles)}.",
            )
        return user

    return _dependency


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Limitador de tasa por ventana deslizante de 60 segundos por IP."""

    def __init__(self, app, max_requests_per_minute: int = 90) -> None:
        super().__init__(app)
        self.max_requests = max_requests_per_minute
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith("/api/health"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        cutoff = now - 60.0

        with self._lock:
            bucket = self._hits[client_ip]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "Demasiadas peticiones. Intenta nuevamente en unos segundos."},
                    headers={"Retry-After": "30"},
                )
            bucket.append(now)

        response = await call_next(request)
        # Regla anti-caché estricta para respuestas de API
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response
