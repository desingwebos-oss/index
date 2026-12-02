-- ============================================================================
-- NexusERP SAT - Esquema Principal PostgreSQL / Supabase
-- Incluye: Roles, Catálogo SAT CFDI 4.0, Inventario (Facturado vs Interno),
-- Costos separados, Movimientos, Cuentas por Cobrar y Cuentas por Pagar.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Tipos enumerados
DO $$ BEGIN
    CREATE TYPE public.app_role AS ENUM ('admin', 'almacen_ventas', 'consulta');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE public.tipo_fiscal_enum AS ENUM ('con_factura', 'sin_factura');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE public.tipo_movimiento_enum AS ENUM (
        'entrada_compra',
        'salida_venta',
        'ajuste_positivo',
        'ajuste_negativo'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE public.estado_credito_enum AS ENUM (
        'pendiente',
        'parcial',
        'pagado',
        'vencido',
        'cancelado'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ----------------------------------------------------------------------------
-- 1. Perfiles de usuarios y control de roles
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.perfiles_usuarios (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    nombre_completo TEXT NOT NULL DEFAULT 'Usuario',
    correo TEXT,
    telefono VARCHAR(25),
    rol public.app_role NOT NULL DEFAULT 'consulta',
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 2. Catálogo SAT CFDI 4.0 (ClaveProdServ, ClaveUnidad y categorías rápidas)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.sat_clave_prod_serv (
    clave VARCHAR(8) PRIMARY KEY,
    descripcion TEXT NOT NULL,
    palabras_similares TEXT NOT NULL DEFAULT '',
    categoria_interna VARCHAR(80) NOT NULL DEFAULT 'General',
    uso_frecuente BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS public.sat_clave_unidad (
    clave VARCHAR(5) PRIMARY KEY,
    nombre TEXT NOT NULL,
    descripcion TEXT NOT NULL DEFAULT '',
    simbolo VARCHAR(20) DEFAULT '',
    uso_frecuente BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS public.sat_categorias_internas (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(80) NOT NULL UNIQUE,
    clave_prod_serv_sugerida VARCHAR(8) REFERENCES public.sat_clave_prod_serv(clave),
    clave_unidad_sugerida VARCHAR(5) REFERENCES public.sat_clave_unidad(clave),
    descripcion TEXT NOT NULL DEFAULT ''
);

-- Índices para búsqueda instantánea en español y por prefijo de código SAT
CREATE INDEX IF NOT EXISTS idx_sat_prod_trgm
    ON public.sat_clave_prod_serv
    USING GIN ((clave || ' ' || descripcion || ' ' || palabras_similares || ' ' || categoria_interna) gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_sat_prod_fts
    ON public.sat_clave_prod_serv
    USING GIN (to_tsvector('spanish', coalesce(descripcion, '') || ' ' || coalesce(palabras_similares, '')));

CREATE INDEX IF NOT EXISTS idx_sat_unidad_trgm
    ON public.sat_clave_unidad
    USING GIN ((clave || ' ' || nombre || ' ' || descripcion) gin_trgm_ops);

-- ----------------------------------------------------------------------------
-- 3. Productos e inventario lógico separado (Facturado vs. Interno)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.productos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku VARCHAR(64) NOT NULL UNIQUE,
    qr_token VARCHAR(64) NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    descripcion TEXT NOT NULL DEFAULT '',
    categoria_interna VARCHAR(80) NOT NULL DEFAULT 'General',
    clave_prod_serv VARCHAR(8) NOT NULL REFERENCES public.sat_clave_prod_serv(clave),
    clave_unidad VARCHAR(5) NOT NULL REFERENCES public.sat_clave_unidad(clave),
    precio_venta NUMERIC(12, 2) NOT NULL CHECK (precio_venta >= 0),
    ubicacion VARCHAR(80) NOT NULL DEFAULT 'Almacén General',
    stock_facturado NUMERIC(12, 3) NOT NULL DEFAULT 0 CHECK (stock_facturado >= 0),
    stock_interno NUMERIC(12, 3) NOT NULL DEFAULT 0 CHECK (stock_interno >= 0),
    stock_minimo NUMERIC(12, 3) NOT NULL DEFAULT 5 CHECK (stock_minimo >= 0),
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    created_by UUID REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_productos_qr_token ON public.productos(qr_token);
CREATE INDEX IF NOT EXISTS idx_productos_sku ON public.productos(sku);
CREATE INDEX IF NOT EXISTS idx_productos_categoria ON public.productos(categoria_interna);
CREATE INDEX IF NOT EXISTS idx_productos_nombre_trgm ON public.productos USING GIN (nombre gin_trgm_ops);

-- Tabla separada para costos y márgenes: SOLO accesible para rol 'admin'
CREATE TABLE IF NOT EXISTS public.productos_costos (
    producto_id UUID PRIMARY KEY REFERENCES public.productos(id) ON DELETE CASCADE,
    ultimo_costo_facturado NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (ultimo_costo_facturado >= 0),
    ultimo_costo_interno NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (ultimo_costo_interno >= 0),
    costo_promedio NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (costo_promedio >= 0),
    margen_estimado_pct NUMERIC(6, 2) NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 4. Clientes y Proveedores
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.clientes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nombre_razon_social TEXT NOT NULL,
    rfc VARCHAR(13) DEFAULT 'XAXX010101000',
    regimen_fiscal VARCHAR(5) DEFAULT '616',
    codigo_postal VARCHAR(5) DEFAULT '',
    telefono VARCHAR(25) DEFAULT '',
    correo TEXT DEFAULT '',
    limite_credito NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (limite_credito >= 0),
    dias_plazo INTEGER NOT NULL DEFAULT 15 CHECK (dias_plazo >= 0),
    saldo_pendiente NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (saldo_pendiente >= 0),
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.proveedores (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nombre_razon_social TEXT NOT NULL,
    rfc VARCHAR(13) DEFAULT '',
    telefono VARCHAR(25) DEFAULT '',
    correo TEXT DEFAULT '',
    dias_plazo_default INTEGER NOT NULL DEFAULT 30 CHECK (dias_plazo_default >= 0),
    saldo_por_pagar NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (saldo_por_pagar >= 0),
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 5. Movimientos de inventario (trazabilidad fiscal y operativa)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.movimientos_inventario (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    producto_id UUID NOT NULL REFERENCES public.productos(id) ON DELETE RESTRICT,
    tipo_movimiento public.tipo_movimiento_enum NOT NULL,
    tipo_fiscal public.tipo_fiscal_enum NOT NULL,
    cantidad NUMERIC(12, 3) NOT NULL CHECK (cantidad > 0),
    precio_unitario NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (precio_unitario >= 0),
    costo_unitario NUMERIC(12, 4) NOT NULL DEFAULT 0 CHECK (costo_unitario >= 0),
    folio_fiscal_uuid VARCHAR(36),
    serie_folio VARCHAR(40) DEFAULT '',
    requiere_factura_venta BOOLEAN NOT NULL DEFAULT FALSE,
    alerta_fiscal TEXT DEFAULT '',
    es_credito BOOLEAN NOT NULL DEFAULT FALSE,
    cliente_id UUID REFERENCES public.clientes(id),
    proveedor_id UUID REFERENCES public.proveedores(id),
    usuario_id UUID NOT NULL REFERENCES auth.users(id),
    notas TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_uuid_si_con_factura_compra CHECK (
        tipo_movimiento <> 'entrada_compra'
        OR tipo_fiscal <> 'con_factura'
        OR (folio_fiscal_uuid IS NOT NULL AND length(trim(folio_fiscal_uuid)) >= 8)
    )
);

CREATE INDEX IF NOT EXISTS idx_movimientos_producto_fecha
    ON public.movimientos_inventario(producto_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_movimientos_usuario
    ON public.movimientos_inventario(usuario_id, created_at DESC);

-- ----------------------------------------------------------------------------
-- 6. Créditos: Cuentas por Cobrar (Clientes) y Cuentas por Pagar (Proveedores)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.cuentas_por_cobrar (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cliente_id UUID NOT NULL REFERENCES public.clientes(id) ON DELETE RESTRICT,
    movimiento_id UUID REFERENCES public.movimientos_inventario(id) ON DELETE SET NULL,
    monto_total NUMERIC(14, 2) NOT NULL CHECK (monto_total > 0),
    monto_pagado NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (monto_pagado >= 0 AND monto_pagado <= monto_total),
    saldo_pendiente NUMERIC(14, 2) GENERATED ALWAYS AS (monto_total - monto_pagado) STORED,
    fecha_emision DATE NOT NULL DEFAULT CURRENT_DATE,
    fecha_vencimiento DATE NOT NULL,
    requiere_factura BOOLEAN NOT NULL DEFAULT FALSE,
    folio_fiscal_uuid VARCHAR(36) DEFAULT '',
    estado public.estado_credito_enum NOT NULL DEFAULT 'pendiente',
    created_by UUID REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.abonos_cxc (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cuenta_id UUID NOT NULL REFERENCES public.cuentas_por_cobrar(id) ON DELETE RESTRICT,
    monto NUMERIC(14, 2) NOT NULL CHECK (monto > 0),
    metodo_pago VARCHAR(40) NOT NULL DEFAULT 'Transferencia',
    referencia VARCHAR(80) DEFAULT '',
    registrado_por UUID NOT NULL REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.cuentas_por_pagar (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    proveedor_id UUID NOT NULL REFERENCES public.proveedores(id) ON DELETE RESTRICT,
    movimiento_id UUID REFERENCES public.movimientos_inventario(id) ON DELETE SET NULL,
    tipo_fiscal public.tipo_fiscal_enum NOT NULL,
    folio_fiscal_uuid VARCHAR(36) DEFAULT '',
    monto_total NUMERIC(14, 2) NOT NULL CHECK (monto_total > 0),
    monto_pagado NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (monto_pagado >= 0 AND monto_pagado <= monto_total),
    saldo_pendiente NUMERIC(14, 2) GENERATED ALWAYS AS (monto_total - monto_pagado) STORED,
    fecha_compra DATE NOT NULL DEFAULT CURRENT_DATE,
    fecha_vencimiento DATE NOT NULL,
    estado public.estado_credito_enum NOT NULL DEFAULT 'pendiente',
    created_by UUID REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.abonos_cxp (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cuenta_id UUID NOT NULL REFERENCES public.cuentas_por_pagar(id) ON DELETE RESTRICT,
    monto NUMERIC(14, 2) NOT NULL CHECK (monto > 0),
    metodo_pago VARCHAR(40) NOT NULL DEFAULT 'Transferencia',
    referencia VARCHAR(80) DEFAULT '',
    registrado_por UUID NOT NULL REFERENCES auth.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 7. Auditoría de acciones críticas (exportaciones, cambios de crédito/precios)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.auditoria_accesos (
    id BIGSERIAL PRIMARY KEY,
    usuario_id UUID REFERENCES auth.users(id),
    accion TEXT NOT NULL,
    entidad TEXT NOT NULL,
    detalle JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
