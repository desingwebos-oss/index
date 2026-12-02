-- ============================================================================
-- NexusERP SAT - Triggers y Funciones RPC Atómicas (PostgreSQL)
-- Garantiza consistencia transaccional en stock, validación fiscal y créditos.
-- ============================================================================

-- 1. Trigger para crear perfil automático al registrarse en auth.users
CREATE OR REPLACE FUNCTION public.handle_new_auth_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO public.perfiles_usuarios (id, nombre_completo, correo, telefono, rol)
    VALUES (
        NEW.id,
        COALESCE(NEW.raw_user_meta_data ->> 'nombre_completo', 'Nuevo Usuario'),
        NEW.email,
        NEW.phone,
        'consulta'::public.app_role
    )
    ON CONFLICT (id) DO UPDATE
    SET correo = COALESCE(EXCLUDED.correo, public.perfiles_usuarios.correo),
        telefono = COALESCE(EXCLUDED.telefono, public.perfiles_usuarios.telefono),
        updated_at = NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_auth_user();

-- 2. Trigger de actualización automática de updated_at
CREATE OR REPLACE FUNCTION public.touch_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_productos_touch ON public.productos;
CREATE TRIGGER trg_productos_touch
    BEFORE UPDATE ON public.productos
    FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();

DROP TRIGGER IF EXISTS trg_clientes_touch ON public.clientes;
CREATE TRIGGER trg_clientes_touch
    BEFORE UPDATE ON public.clientes
    FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();

DROP TRIGGER IF EXISTS trg_proveedores_touch ON public.proveedores;
CREATE TRIGGER trg_proveedores_touch
    BEFORE UPDATE ON public.proveedores
    FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();

-- 3. RPC Atómica: Registrar movimiento de inventario + control fiscal + crédito
CREATE OR REPLACE FUNCTION public.rpc_registrar_movimiento(
    p_producto_id UUID,
    p_tipo_movimiento public.tipo_movimiento_enum,
    p_tipo_fiscal public.tipo_fiscal_enum,
    p_cantidad NUMERIC,
    p_precio_unitario NUMERIC,
    p_costo_unitario NUMERIC,
    p_folio_fiscal_uuid TEXT,
    p_serie_folio TEXT,
    p_requiere_factura_venta BOOLEAN,
    p_es_credito BOOLEAN,
    p_cliente_id UUID,
    p_proveedor_id UUID,
    p_usuario_id UUID,
    p_notas TEXT DEFAULT '',
    p_forzar_venta_sin_factura BOOLEAN DEFAULT FALSE
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_prod public.productos%ROWTYPE;
    v_cliente public.clientes%ROWTYPE;
    v_proveedor public.proveedores%ROWTYPE;
    v_rol public.app_role;
    v_mov_id UUID;
    v_monto_total NUMERIC(14, 2);
    v_alerta_fiscal TEXT := '';
    v_stock_total NUMERIC(12, 3);
    v_descuento_facturado NUMERIC(12, 3) := 0;
    v_descuento_interno NUMERIC(12, 3) := 0;
    v_restante NUMERIC(12, 3);
    v_fecha_venc DATE;
    v_tiene_vencidos BOOLEAN := FALSE;
BEGIN
    IF p_cantidad IS NULL OR p_cantidad <= 0 THEN
        RAISE EXCEPTION 'La cantidad debe ser mayor a cero.';
    END IF;

    SELECT rol INTO v_rol
    FROM public.perfiles_usuarios
    WHERE id = p_usuario_id AND activo = TRUE;

    IF v_rol IS NULL OR v_rol NOT IN ('admin', 'almacen_ventas') THEN
        RAISE EXCEPTION 'Permiso denegado: tu rol (%) no puede registrar movimientos.', COALESCE(v_rol::TEXT, 'sin_perfil');
    END IF;

    -- Bloqueo pesimista de fila para evitar condiciones de carrera en stock
    SELECT * INTO v_prod
    FROM public.productos
    WHERE id = p_producto_id AND activo = TRUE
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Producto no encontrado o inactivo.';
    END IF;

    -- ------------------------------------------------------------------------
    -- ENTRADAS / COMPRAS / AJUSTES POSITIVOS
    -- ------------------------------------------------------------------------
    IF p_tipo_movimiento IN ('entrada_compra', 'ajuste_positivo') THEN
        IF p_tipo_movimiento = 'entrada_compra' AND p_tipo_fiscal = 'con_factura' THEN
            IF p_folio_fiscal_uuid IS NULL OR length(trim(p_folio_fiscal_uuid)) < 8 THEN
                RAISE EXCEPTION 'Las compras con factura requieren capturar el Folio Fiscal / UUID.';
            END IF;
        END IF;

        IF p_tipo_fiscal = 'con_factura' THEN
            UPDATE public.productos
            SET stock_facturado = stock_facturado + p_cantidad
            WHERE id = p_producto_id;
        ELSE
            UPDATE public.productos
            SET stock_interno = stock_interno + p_cantidad
            WHERE id = p_producto_id;
        END IF;

        -- Actualizar tabla de costos (protegida solo para admin)
        IF p_costo_unitario > 0 THEN
            v_stock_total := v_prod.stock_facturado + v_prod.stock_interno;
            INSERT INTO public.productos_costos (
                producto_id,
                ultimo_costo_facturado,
                ultimo_costo_interno,
                costo_promedio,
                margen_estimado_pct
            )
            VALUES (
                p_producto_id,
                CASE WHEN p_tipo_fiscal = 'con_factura' THEN p_costo_unitario ELSE 0 END,
                CASE WHEN p_tipo_fiscal = 'sin_factura' THEN p_costo_unitario ELSE 0 END,
                p_costo_unitario,
                CASE WHEN v_prod.precio_venta > 0
                     THEN ROUND(((v_prod.precio_venta - p_costo_unitario) / v_prod.precio_venta) * 100, 2)
                     ELSE 0 END
            )
            ON CONFLICT (producto_id) DO UPDATE SET
                ultimo_costo_facturado = CASE
                    WHEN p_tipo_fiscal = 'con_factura' THEN p_costo_unitario
                    ELSE public.productos_costos.ultimo_costo_facturado END,
                ultimo_costo_interno = CASE
                    WHEN p_tipo_fiscal = 'sin_factura' THEN p_costo_unitario
                    ELSE public.productos_costos.ultimo_costo_interno END,
                costo_promedio = CASE
                    WHEN (v_stock_total + p_cantidad) > 0
                    THEN ROUND(((public.productos_costos.costo_promedio * v_stock_total) + (p_costo_unitario * p_cantidad)) / (v_stock_total + p_cantidad), 4)
                    ELSE p_costo_unitario END,
                margen_estimado_pct = CASE
                    WHEN v_prod.precio_venta > 0
                    THEN ROUND(((v_prod.precio_venta - p_costo_unitario) / v_prod.precio_venta) * 100, 2)
                    ELSE 0 END,
                updated_at = NOW();
        END IF;

        -- Si es compra a crédito con proveedor -> Cuenta por Pagar
        IF p_tipo_movimiento = 'entrada_compra' AND p_es_credito THEN
            IF p_proveedor_id IS NULL THEN
                RAISE EXCEPTION 'Debe seleccionar un proveedor para registrar una compra a crédito.';
            END IF;

            SELECT * INTO v_proveedor
            FROM public.proveedores
            WHERE id = p_proveedor_id AND activo = TRUE
            FOR UPDATE;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Proveedor no encontrado o inactivo.';
            END IF;

            v_monto_total := ROUND(p_cantidad * p_costo_unitario, 2);
            IF v_monto_total <= 0 THEN
                RAISE EXCEPTION 'El monto de compra a crédito debe ser mayor a cero.';
            END IF;

            v_fecha_venc := CURRENT_DATE + v_proveedor.dias_plazo_default;

            INSERT INTO public.movimientos_inventario (
                producto_id, tipo_movimiento, tipo_fiscal, cantidad, precio_unitario, costo_unitario,
                folio_fiscal_uuid, serie_folio, requiere_factura_venta, alerta_fiscal,
                es_credito, proveedor_id, usuario_id, notas
            )
            VALUES (
                p_producto_id, p_tipo_movimiento, p_tipo_fiscal, p_cantidad, p_precio_unitario, p_costo_unitario,
                NULLIF(trim(p_folio_fiscal_uuid), ''), COALESCE(p_serie_folio, ''), FALSE, '',
                TRUE, p_proveedor_id, p_usuario_id, COALESCE(p_notas, '')
            )
            RETURNING id INTO v_mov_id;

            INSERT INTO public.cuentas_por_pagar (
                proveedor_id, movimiento_id, tipo_fiscal, folio_fiscal_uuid,
                monto_total, fecha_compra, fecha_vencimiento, created_by
            )
            VALUES (
                p_proveedor_id, v_mov_id, p_tipo_fiscal, COALESCE(p_folio_fiscal_uuid, ''),
                v_monto_total, CURRENT_DATE, v_fecha_venc, p_usuario_id
            );

            UPDATE public.proveedores
            SET saldo_por_pagar = saldo_por_pagar + v_monto_total
            WHERE id = p_proveedor_id;
        ELSE
            INSERT INTO public.movimientos_inventario (
                producto_id, tipo_movimiento, tipo_fiscal, cantidad, precio_unitario, costo_unitario,
                folio_fiscal_uuid, serie_folio, requiere_factura_venta, alerta_fiscal,
                es_credito, proveedor_id, usuario_id, notas
            )
            VALUES (
                p_producto_id, p_tipo_movimiento, p_tipo_fiscal, p_cantidad, p_precio_unitario, p_costo_unitario,
                NULLIF(trim(p_folio_fiscal_uuid), ''), COALESCE(p_serie_folio, ''), FALSE, '',
                FALSE, p_proveedor_id, p_usuario_id, COALESCE(p_notas, '')
            )
            RETURNING id INTO v_mov_id;
        END IF;

    -- ------------------------------------------------------------------------
    -- SALIDAS / VENTAS / AJUSTES NEGATIVOS
    -- ------------------------------------------------------------------------
    ELSE
        v_stock_total := v_prod.stock_facturado + v_prod.stock_interno;
        IF v_stock_total < p_cantidad THEN
            RAISE EXCEPTION 'Stock insuficiente. Disponible total: %, solicitado: %.', v_stock_total, p_cantidad;
        END IF;

        -- Validación fiscal preventiva
        IF p_requiere_factura_venta AND v_prod.stock_facturado < p_cantidad THEN
            v_alerta_fiscal := format(
                'ALERTA FISCAL: El cliente requiere factura pero solo hay %s pzas facturadas y %s pzas sin factura.',
                v_prod.stock_facturado, v_prod.stock_interno
            );
            IF NOT p_forzar_venta_sin_factura THEN
                RAISE EXCEPTION '%', v_alerta_fiscal;
            END IF;
        END IF;

        -- Descuento prioritario según requerimiento fiscal
        IF p_requiere_factura_venta OR p_tipo_fiscal = 'con_factura' THEN
            v_descuento_facturado := LEAST(v_prod.stock_facturado, p_cantidad);
            v_restante := p_cantidad - v_descuento_facturado;
            v_descuento_interno := v_restante;
        ELSE
            v_descuento_interno := LEAST(v_prod.stock_interno, p_cantidad);
            v_restante := p_cantidad - v_descuento_interno;
            v_descuento_facturado := v_restante;
        END IF;

        UPDATE public.productos
        SET stock_facturado = stock_facturado - v_descuento_facturado,
            stock_interno = stock_interno - v_descuento_interno
        WHERE id = p_producto_id;

        -- Validación de crédito de cliente si es venta a crédito
        IF p_tipo_movimiento = 'salida_venta' AND p_es_credito THEN
            IF p_cliente_id IS NULL THEN
                RAISE EXCEPTION 'Debe seleccionar un cliente para autorizar una venta a crédito.';
            END IF;

            SELECT * INTO v_cliente
            FROM public.clientes
            WHERE id = p_cliente_id AND activo = TRUE
            FOR UPDATE;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Cliente no encontrado o inactivo.';
            END IF;

            v_monto_total := ROUND(p_cantidad * COALESCE(NULLIF(p_precio_unitario, 0), v_prod.precio_venta), 2);

            SELECT EXISTS (
                SELECT 1 FROM public.cuentas_por_cobrar
                WHERE cliente_id = p_cliente_id
                  AND estado IN ('pendiente', 'parcial', 'vencido')
                  AND saldo_pendiente > 0
                  AND fecha_vencimiento < CURRENT_DATE
            ) INTO v_tiene_vencidos;

            IF v_tiene_vencidos THEN
                RAISE EXCEPTION 'Crédito bloqueado: el cliente % tiene saldos vencidos pendientes.', v_cliente.nombre_razon_social;
            END IF;

            IF (v_cliente.saldo_pendiente + v_monto_total) > v_cliente.limite_credito THEN
                RAISE EXCEPTION 'Límite de crédito excedido para %. Límite: $%, Saldo actual: $%, Venta: $%.',
                    v_cliente.nombre_razon_social, v_cliente.limite_credito, v_cliente.saldo_pendiente, v_monto_total;
            END IF;

            v_fecha_venc := CURRENT_DATE + v_cliente.dias_plazo;

            INSERT INTO public.movimientos_inventario (
                producto_id, tipo_movimiento, tipo_fiscal, cantidad, precio_unitario, costo_unitario,
                folio_fiscal_uuid, serie_folio, requiere_factura_venta, alerta_fiscal,
                es_credito, cliente_id, usuario_id, notas
            )
            VALUES (
                p_producto_id, p_tipo_movimiento,
                CASE WHEN p_requiere_factura_venta THEN 'con_factura'::public.tipo_fiscal_enum ELSE p_tipo_fiscal END,
                p_cantidad, COALESCE(NULLIF(p_precio_unitario, 0), v_prod.precio_venta), 0,
                NULLIF(trim(p_folio_fiscal_uuid), ''), COALESCE(p_serie_folio, ''), p_requiere_factura_venta, v_alerta_fiscal,
                TRUE, p_cliente_id, p_usuario_id, COALESCE(p_notas, '')
            )
            RETURNING id INTO v_mov_id;

            INSERT INTO public.cuentas_por_cobrar (
                cliente_id, movimiento_id, monto_total, fecha_emision, fecha_vencimiento,
                requiere_factura, folio_fiscal_uuid, created_by
            )
            VALUES (
                p_cliente_id, v_mov_id, v_monto_total, CURRENT_DATE, v_fecha_venc,
                p_requiere_factura_venta, COALESCE(p_folio_fiscal_uuid, ''), p_usuario_id
            );

            UPDATE public.clientes
            SET saldo_pendiente = saldo_pendiente + v_monto_total
            WHERE id = p_cliente_id;
        ELSE
            INSERT INTO public.movimientos_inventario (
                producto_id, tipo_movimiento, tipo_fiscal, cantidad, precio_unitario, costo_unitario,
                folio_fiscal_uuid, serie_folio, requiere_factura_venta, alerta_fiscal,
                es_credito, cliente_id, usuario_id, notas
            )
            VALUES (
                p_producto_id, p_tipo_movimiento,
                CASE WHEN p_requiere_factura_venta THEN 'con_factura'::public.tipo_fiscal_enum ELSE p_tipo_fiscal END,
                p_cantidad, COALESCE(NULLIF(p_precio_unitario, 0), v_prod.precio_venta), 0,
                NULLIF(trim(p_folio_fiscal_uuid), ''), COALESCE(p_serie_folio, ''), p_requiere_factura_venta, v_alerta_fiscal,
                FALSE, p_cliente_id, p_usuario_id, COALESCE(p_notas, '')
            )
            RETURNING id INTO v_mov_id;
        END IF;
    END IF;

    SELECT * INTO v_prod FROM public.productos WHERE id = p_producto_id;

    RETURN jsonb_build_object(
        'movimiento_id', v_mov_id,
        'producto_id', v_prod.id,
        'stock_facturado', v_prod.stock_facturado,
        'stock_interno', v_prod.stock_interno,
        'stock_total', (v_prod.stock_facturado + v_prod.stock_interno),
        'alerta_fiscal', v_alerta_fiscal
    );
END;
$$;

-- 4. RPC Atómica: Registrar abono a Cuenta por Cobrar (CxC)
CREATE OR REPLACE FUNCTION public.rpc_registrar_abono_cxc(
    p_cuenta_id UUID,
    p_monto NUMERIC,
    p_metodo_pago TEXT,
    p_referencia TEXT,
    p_usuario_id UUID
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_cta public.cuentas_por_cobrar%ROWTYPE;
    v_nuevo_pagado NUMERIC(14, 2);
    v_nuevo_saldo NUMERIC(14, 2);
    v_nuevo_estado public.estado_credito_enum;
BEGIN
    IF p_monto IS NULL OR p_monto <= 0 THEN
        RAISE EXCEPTION 'El monto del abono debe ser mayor a cero.';
    END IF;

    SELECT * INTO v_cta
    FROM public.cuentas_por_cobrar
    WHERE id = p_cuenta_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Cuenta por cobrar no encontrada.';
    END IF;

    IF p_monto > v_cta.saldo_pendiente THEN
        RAISE EXCEPTION 'El abono ($%) excede el saldo pendiente ($%).', p_monto, v_cta.saldo_pendiente;
    END IF;

    v_nuevo_pagado := v_cta.monto_pagado + p_monto;
    v_nuevo_saldo := v_cta.monto_total - v_nuevo_pagado;
    v_nuevo_estado := CASE WHEN v_nuevo_saldo <= 0 THEN 'pagado'::public.estado_credito_enum ELSE 'parcial'::public.estado_credito_enum END;

    INSERT INTO public.abonos_cxc (cuenta_id, monto, metodo_pago, referencia, registrado_por)
    VALUES (p_cuenta_id, p_monto, COALESCE(p_metodo_pago, 'Transferencia'), COALESCE(p_referencia, ''), p_usuario_id);

    UPDATE public.cuentas_por_cobrar
    SET monto_pagado = v_nuevo_pagado,
        estado = v_nuevo_estado
    WHERE id = p_cuenta_id;

    UPDATE public.clientes
    SET saldo_pendiente = GREATEST(0, saldo_pendiente - p_monto)
    WHERE id = v_cta.cliente_id;

    RETURN jsonb_build_object(
        'cuenta_id', p_cuenta_id,
        'nuevo_saldo', v_nuevo_saldo,
        'estado', v_nuevo_estado
    );
END;
$$;

-- 5. RPC Atómica: Registrar abono a Cuenta por Pagar (CxP)
CREATE OR REPLACE FUNCTION public.rpc_registrar_abono_cxp(
    p_cuenta_id UUID,
    p_monto NUMERIC,
    p_metodo_pago TEXT,
    p_referencia TEXT,
    p_usuario_id UUID
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_cta public.cuentas_por_pagar%ROWTYPE;
    v_nuevo_pagado NUMERIC(14, 2);
    v_nuevo_saldo NUMERIC(14, 2);
    v_nuevo_estado public.estado_credito_enum;
BEGIN
    IF p_monto IS NULL OR p_monto <= 0 THEN
        RAISE EXCEPTION 'El monto del abono debe ser mayor a cero.';
    END IF;

    SELECT * INTO v_cta
    FROM public.cuentas_por_pagar
    WHERE id = p_cuenta_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Cuenta por pagar no encontrada.';
    END IF;

    IF p_monto > v_cta.saldo_pendiente THEN
        RAISE EXCEPTION 'El abono ($%) excede el saldo por pagar ($%).', p_monto, v_cta.saldo_pendiente;
    END IF;

    v_nuevo_pagado := v_cta.monto_pagado + p_monto;
    v_nuevo_saldo := v_cta.monto_total - v_nuevo_pagado;
    v_nuevo_estado := CASE WHEN v_nuevo_saldo <= 0 THEN 'pagado'::public.estado_credito_enum ELSE 'parcial'::public.estado_credito_enum END;

    INSERT INTO public.abonos_cxp (cuenta_id, monto, metodo_pago, referencia, registrado_por)
    VALUES (p_cuenta_id, p_monto, COALESCE(p_metodo_pago, 'Transferencia'), COALESCE(p_referencia, ''), p_usuario_id);

    UPDATE public.cuentas_por_pagar
    SET monto_pagado = v_nuevo_pagado,
        estado = v_nuevo_estado
    WHERE id = p_cuenta_id;

    UPDATE public.proveedores
    SET saldo_por_pagar = GREATEST(0, saldo_por_pagar - p_monto)
    WHERE id = v_cta.proveedor_id;

    RETURN jsonb_build_object(
        'cuenta_id', p_cuenta_id,
        'nuevo_saldo', v_nuevo_saldo,
        'estado', v_nuevo_estado
    );
END;
$$;
