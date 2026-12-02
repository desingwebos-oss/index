-- ============================================================================
-- NexusERP SAT - Políticas Row Level Security (RLS) Anti-Extracción
-- Roles: admin | almacen_ventas | consulta
-- ============================================================================

-- Helper seguro para obtener el rol del usuario autenticado
CREATE OR REPLACE FUNCTION public.get_user_role()
RETURNS public.app_role
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT COALESCE(
        (SELECT rol FROM public.perfiles_usuarios WHERE id = auth.uid() AND activo = TRUE),
        'consulta'::public.app_role
    );
$$;

CREATE OR REPLACE FUNCTION public.is_active_user()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.perfiles_usuarios
        WHERE id = auth.uid() AND activo = TRUE
    );
$$;

-- Habilitar RLS en TODAS las tablas
ALTER TABLE public.perfiles_usuarios ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sat_clave_prod_serv ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sat_clave_unidad ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sat_categorias_internas ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.productos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.productos_costos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clientes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.proveedores ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.movimientos_inventario ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cuentas_por_cobrar ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.abonos_cxc ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cuentas_por_pagar ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.abonos_cxp ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auditoria_accesos ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 1. perfiles_usuarios: cada quien ve su propio perfil; solo admin gestiona todos
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "perfil_select_self_or_admin" ON public.perfiles_usuarios;
CREATE POLICY "perfil_select_self_or_admin"
    ON public.perfiles_usuarios FOR SELECT
    USING (auth.uid() = id OR public.get_user_role() = 'admin');

DROP POLICY IF EXISTS "perfil_admin_all" ON public.perfiles_usuarios;
CREATE POLICY "perfil_admin_all"
    ON public.perfiles_usuarios FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

-- ----------------------------------------------------------------------------
-- 2. Catálogo SAT: lectura para usuarios autenticados activos; escritura solo admin
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "sat_prod_select_auth" ON public.sat_clave_prod_serv;
CREATE POLICY "sat_prod_select_auth"
    ON public.sat_clave_prod_serv FOR SELECT
    USING (public.is_active_user());

DROP POLICY IF EXISTS "sat_prod_admin_write" ON public.sat_clave_prod_serv;
CREATE POLICY "sat_prod_admin_write"
    ON public.sat_clave_prod_serv FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

DROP POLICY IF EXISTS "sat_unidad_select_auth" ON public.sat_clave_unidad;
CREATE POLICY "sat_unidad_select_auth"
    ON public.sat_clave_unidad FOR SELECT
    USING (public.is_active_user());

DROP POLICY IF EXISTS "sat_unidad_admin_write" ON public.sat_clave_unidad;
CREATE POLICY "sat_unidad_admin_write"
    ON public.sat_clave_unidad FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

DROP POLICY IF EXISTS "sat_cat_select_auth" ON public.sat_categorias_internas;
CREATE POLICY "sat_cat_select_auth"
    ON public.sat_categorias_internas FOR SELECT
    USING (public.is_active_user());

DROP POLICY IF EXISTS "sat_cat_admin_write" ON public.sat_categorias_internas;
CREATE POLICY "sat_cat_admin_write"
    ON public.sat_categorias_internas FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

-- ----------------------------------------------------------------------------
-- 3. Productos: lectura operativa (sin costos); alta/edición solo admin o almacen_ventas
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "productos_select_active" ON public.productos;
CREATE POLICY "productos_select_active"
    ON public.productos FOR SELECT
    USING (public.is_active_user() AND activo = TRUE);

DROP POLICY IF EXISTS "productos_insert_ops" ON public.productos;
CREATE POLICY "productos_insert_ops"
    ON public.productos FOR INSERT
    WITH CHECK (public.get_user_role() IN ('admin', 'almacen_ventas'));

DROP POLICY IF EXISTS "productos_update_admin_only" ON public.productos;
CREATE POLICY "productos_update_admin_only"
    ON public.productos FOR UPDATE
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

DROP POLICY IF EXISTS "productos_delete_admin_only" ON public.productos;
CREATE POLICY "productos_delete_admin_only"
    ON public.productos FOR DELETE
    USING (public.get_user_role() = 'admin');

-- ----------------------------------------------------------------------------
-- 4. Costos reales y márgenes: EXCLUSIVO DE ADMIN
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "costos_admin_only" ON public.productos_costos;
CREATE POLICY "costos_admin_only"
    ON public.productos_costos FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

-- ----------------------------------------------------------------------------
-- 5. Clientes y Proveedores: EXCLUSIVO DE ADMIN en acceso directo
-- (Operativos validan crédito mediante backend Python / RPC seguro sin volcar carteras)
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "clientes_admin_only" ON public.clientes;
CREATE POLICY "clientes_admin_only"
    ON public.clientes FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

DROP POLICY IF EXISTS "proveedores_admin_only" ON public.proveedores;
CREATE POLICY "proveedores_admin_only"
    ON public.proveedores FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

-- ----------------------------------------------------------------------------
-- 6. Movimientos: admin ve todos; almacen_ventas solo sus movimientos recientes
--    y consulta no puede extraer historial financiero ni costos
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "movimientos_select_scoped" ON public.movimientos_inventario;
CREATE POLICY "movimientos_select_scoped"
    ON public.movimientos_inventario FOR SELECT
    USING (
        public.get_user_role() = 'admin'
        OR (
            public.get_user_role() = 'almacen_ventas'
            AND usuario_id = auth.uid()
            AND created_at >= NOW() - INTERVAL '7 days'
        )
    );

-- Las inserciones directas se canalizan por RPC atómica; solo admin puede insertar directo si lo requiere
DROP POLICY IF EXISTS "movimientos_admin_write" ON public.movimientos_inventario;
CREATE POLICY "movimientos_admin_write"
    ON public.movimientos_inventario FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

-- ----------------------------------------------------------------------------
-- 7. Cuentas por Cobrar / Pagar y Auditoría: EXCLUSIVO DE ADMIN
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "cxc_admin_only" ON public.cuentas_por_cobrar;
CREATE POLICY "cxc_admin_only"
    ON public.cuentas_por_cobrar FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

DROP POLICY IF EXISTS "abonos_cxc_admin_only" ON public.abonos_cxc;
CREATE POLICY "abonos_cxc_admin_only"
    ON public.abonos_cxc FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

DROP POLICY IF EXISTS "cxp_admin_only" ON public.cuentas_por_pagar;
CREATE POLICY "cxp_admin_only"
    ON public.cuentas_por_pagar FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

DROP POLICY IF EXISTS "abonos_cxp_admin_only" ON public.abonos_cxp;
CREATE POLICY "abonos_cxp_admin_only"
    ON public.abonos_cxp FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

DROP POLICY IF EXISTS "auditoria_admin_only" ON public.auditoria_accesos;
CREATE POLICY "auditoria_admin_only"
    ON public.auditoria_accesos FOR ALL
    USING (public.get_user_role() = 'admin')
    WITH CHECK (public.get_user_role() = 'admin');

-- Blindaje extra: revocar acceso anónimo (anon) sobre tablas de negocio
REVOKE ALL ON public.perfiles_usuarios FROM anon;
REVOKE ALL ON public.productos FROM anon;
REVOKE ALL ON public.productos_costos FROM anon;
REVOKE ALL ON public.clientes FROM anon;
REVOKE ALL ON public.proveedores FROM anon;
REVOKE ALL ON public.movimientos_inventario FROM anon;
REVOKE ALL ON public.cuentas_por_cobrar FROM anon;
REVOKE ALL ON public.abonos_cxc FROM anon;
REVOKE ALL ON public.cuentas_por_pagar FROM anon;
REVOKE ALL ON public.abonos_cxp FROM anon;
REVOKE ALL ON public.auditoria_accesos FROM anon;
