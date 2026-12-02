"""Cliente ligero para Supabase PostgREST, Auth y RPCs sobre httpx."""

from typing import Any, Dict, List, Optional
import httpx
from fastapi import HTTPException, status

from app.config import Settings


class SupabaseClient:
    """Encapsula llamadas REST/RPC hacia Supabase respetando RLS o Service Role."""

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.supabase_url.rstrip("/")
        self.anon_key = settings.supabase_anon_key
        self.service_key = settings.supabase_service_role_key
        self._timeout = httpx.Timeout(15.0, connect=5.0)

    def _headers(self, bearer_token: Optional[str] = None, use_service_role: bool = False) -> Dict[str, str]:
        api_key = self.service_key if use_service_role else self.anon_key
        headers = {
            "apikey": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        # Las llaves modernas (sb_publishable_ / sb_secret_) van solo en "apikey";
        # "Authorization: Bearer" debe llevar únicamente un JWT válido (usuario o legacy key).
        if use_service_role:
            if not self.service_key.startswith("sb_secret_"):
                headers["Authorization"] = f"Bearer {self.service_key}"
        elif bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        elif not self.anon_key.startswith("sb_publishable_"):
            headers["Authorization"] = f"Bearer {self.anon_key}"
        return headers

    async def select(
        self,
        table: str,
        params: Optional[Dict[str, str]] = None,
        bearer_token: Optional[str] = None,
        use_service_role: bool = False,
    ) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/rest/v1/{table}"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(
                url,
                params=params or {},
                headers=self._headers(bearer_token=bearer_token, use_service_role=use_service_role),
            )
        if resp.status_code >= 400:
            self._raise_postgrest_error(resp)
        return resp.json()

    async def insert(
        self,
        table: str,
        payload: Dict[str, Any],
        bearer_token: Optional[str] = None,
        use_service_role: bool = False,
    ) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/rest/v1/{table}"
        headers = self._headers(bearer_token=bearer_token, use_service_role=use_service_role)
        headers["Prefer"] = "return=representation"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code >= 400:
            self._raise_postgrest_error(resp)
        return resp.json()

    async def update(
        self,
        table: str,
        filters: Dict[str, str],
        payload: Dict[str, Any],
        bearer_token: Optional[str] = None,
        use_service_role: bool = False,
    ) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/rest/v1/{table}"
        headers = self._headers(bearer_token=bearer_token, use_service_role=use_service_role)
        headers["Prefer"] = "return=representation"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.patch(url, params=filters, json=payload, headers=headers)
        if resp.status_code >= 400:
            self._raise_postgrest_error(resp)
        return resp.json()

    async def rpc(
        self,
        fn_name: str,
        payload: Dict[str, Any],
        use_service_role: bool = True,
        bearer_token: Optional[str] = None,
    ) -> Any:
        url = f"{self.base_url}/rest/v1/rpc/{fn_name}"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                url,
                json=payload,
                headers=self._headers(bearer_token=bearer_token, use_service_role=use_service_role),
            )
        if resp.status_code >= 400:
            self._raise_postgrest_error(resp)
        return resp.json()

    async def verify_auth_user(self, bearer_token: str) -> Dict[str, Any]:
        """Respaldo oficial contra Supabase Auth /auth/v1/user cuando no hay secret local."""
        url = f"{self.base_url}/auth/v1/user"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(
                url,
                headers={"apikey": self.anon_key, "Authorization": f"Bearer {bearer_token}"},
            )
        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesión inválida o expirada.",
            )
        return resp.json()

    @staticmethod
    def _raise_postgrest_error(resp: httpx.Response) -> None:
        try:
            err = resp.json()
            msg = err.get("message") or err.get("details") or resp.text
        except Exception:
            msg = resp.text
        code = status.HTTP_400_BAD_REQUEST if resp.status_code < 500 else status.HTTP_502_BAD_GATEWAY
        if resp.status_code in (401, 403):
            code = resp.status_code
        raise HTTPException(status_code=code, detail=msg)
