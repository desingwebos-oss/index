# NexusERP SAT — Control Ejecutivo de Inventarios, QR, CFDI 4.0 y Créditos

Plataforma ejecutiva ligera diseñada como **PWA** (Progressive Web App) con arquitectura **cero datos en el navegador**, respaldada por **Supabase (Auth Correo/Teléfono + PostgreSQL RLS)** y un backend en **Python (FastAPI)** para lógica crítica, etiquetas QR y exportación **UTF-8** a Excel y PDF.

---

## 1. Arquitectura y Seguridad Anti-Extracción

- **Frontend PWA (`frontend/`):** HTML5 puro, CSS moderno responsivo (PC y celular) y JavaScript vainilla sin frameworks pesados.
  - **Cero almacenamiento local:** No utiliza `localStorage`, `sessionStorage` ni `IndexedDB`. El JWT y los datos viven únicamente en memoria RAM y se borran al pulsar **Limpiar pantalla** o **Cerrar sesión**.
  - **Service Worker (`sw.js`):** Cachea exclusivamente activos estáticos (`index.html`, `styles.css`, `js/*.js`, íconos). Toda llamada a `/api/*` o `supabase.co` se ejecuta con `cache: "no-store"`.
- **Supabase (`database/`):**
  - Autenticación por **Correo + Contraseña** y **Teléfono + SMS OTP**.
  - **Row Level Security (RLS)** estricto para 3 roles (`admin`, `almacen_ventas`, `consulta`).
  - Los costos reales y márgenes viven en `productos_costos`, y las carteras (`clientes`, `proveedores`, `cuentas_por_cobrar`, `cuentas_por_pagar`) están bloqueadas por RLS exclusivamente para el rol `admin`.
- **Backend FastAPI (`backend/`):**
  - Valida el JWT de Supabase en cada petición y verifica el rol autoritativo en PostgreSQL.
  - Ejecuta movimientos de inventario y abonos mediante funciones RPC atómicas (`SELECT ... FOR UPDATE`).
  - Incluye Rate Limiting por IP, generación de etiquetas QR e informes en **Excel (`.xlsx`) y PDF en UTF-8**.

---

## 2. Estructura del Proyecto

```text
nexus-erp-sat/
├── .gitignore
├── .env.example
├── README.md
├── database/
│   ├── 01_schema.sql
│   ├── 02_rls_policies.sql
│   ├── 03_functions_rpc.sql
│   └── 04_seed_sat_catalog.sql
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── security.py
│       ├── supabase_client.py
│       ├── schemas.py
│       ├── routers/
│       └── services/
└── frontend/
    ├── index.html
    ├── manifest.json
    ├── sw.js
    ├── icons/
    ├── css/styles.css
    └── js/
```

---

## 3. Guía de Configuración en Supabase

1. Crea un proyecto nuevo en [Supabase](https://supabase.com).
2. Ve a **SQL Editor** y ejecuta los scripts en este orden exacto:
   1. `database/01_schema.sql`
   2. `database/02_rls_policies.sql`
   3. `database/03_functions_rpc.sql`
   4. `database/04_seed_sat_catalog.sql`
3. Ve a **Authentication → Providers**:
   - Activa **Email** (correo y contraseña).
   - Activa **Phone** y configura tu proveedor SMS (por ejemplo, Twilio o MessageBird) para acceso con OTP en celular.
4. Crea tu primer usuario desde **Authentication → Users → Add user** y promuévelo a `admin` en el SQL Editor:
   ```sql
   UPDATE public.perfiles_usuarios
   SET rol = 'admin', nombre_completo = 'Administrador General'
   WHERE correo = 'tu-correo@empresa.mx';
   ```
5. Copia tus credenciales desde **Project Settings → API**:
   - `Project URL` (`SUPABASE_URL`)
   - `anon public` (`SUPABASE_ANON_KEY`)
   - `service_role` (`SUPABASE_SERVICE_ROLE_KEY`) — **solo en el `.env` del backend, jamás en el frontend**.
   - `JWT Secret` (`SUPABASE_JWT_SECRET`)

---

## 4. Ejecución en Local

### A. Backend (Python / FastAPI)
```bash
cd nexus-erp-sat
cp .env.example .env
# Edita .env con tus llaves de Supabase

python -m venv .venv
# En Windows PowerShell:
.venv\Scripts\Activate.ps1
# En Linux/macOS:
# source .venv/bin/activate

pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

> **Nota sobre fuentes UTF-8 para PDF en Linux/Docker:** Instala `fonts-dejavu-core` (`apt-get install -y fonts-dejavu-core`) o coloca `DejaVuSans.ttf` y `DejaVuSans-Bold.ttf` en `backend/assets/fonts/` para garantizar todos los acentos (`áéíóúñ`) y símbolos (`¿¡«»—`).

### B. Frontend PWA
1. Edita `frontend/js/config.js` con tu `SUPABASE_URL`, `SUPABASE_ANON_KEY` y `API_BASE_URL` (`http://127.0.0.1:8000` en local).
2. Sirve la carpeta `frontend/` con un servidor estático (necesario para Service Worker y cámara):
```bash
cd frontend
python -m http.server 8080
```
3. Abre `http://localhost:8080` en PC o usa un túnel HTTPS (como Cloudflare Tunnel o ngrok) para probar la cámara trasera e instalación PWA en celular.

---

## 5. Subir a GitHub de Forma Segura

1. Verifica que `.env` **NO** aparezca en `git status` (está protegido por `.gitignore`).
2. Inicializa y sube tu repositorio:
```bash
git init
git add .
git commit -m "feat: plataforma ejecutiva NexusERP SAT PWA + FastAPI + Supabase RLS"
git branch -M main
git remote add origin https://github.com/TU-USUARIO/nexus-erp-sat.git
git push -u origin main
```
