-- ============================================================================
-- NexusERP SAT - Semilla Inicial del Catálogo SAT (CFDI 4.0)
-- Claves de uso frecuente + agrupación por categorías internas rápidas.
-- Nota: Puede ampliarse importando el CSV oficial del SAT (c_ClaveProdServ).
-- ============================================================================

INSERT INTO public.sat_clave_unidad (clave, nombre, descripcion, simbolo, uso_frecuente) VALUES
('H87', 'Pieza', 'Unidad de conteo que define el número de piezas individuales.', 'pza', TRUE),
('E48', 'Unidad de servicio', 'Unidad estándar para facturación de servicios generales.', 'serv', TRUE),
('ACT', 'Actividad', 'Unidad para servicios o actividades administrativas y técnicas.', 'act', TRUE),
('KGM', 'Kilogramo', 'Unidad base de masa en el sistema métrico.', 'kg', TRUE),
('GRM', 'Gramo', 'Milésima parte de un kilogramo.', 'g', TRUE),
('LTR', 'Litro', 'Unidad de volumen equivalente a un decímetro cúbico.', 'L', TRUE),
('MTR', 'Metro', 'Unidad base de longitud.', 'm', TRUE),
('MTK', 'Metro cuadrado', 'Unidad de superficie.', 'm²', TRUE),
('XBX', 'Caja', 'Contenedor rígido para empaque y distribución.', 'caja', TRUE),
('XPK', 'Paquete', 'Conjunto de artículos empacados como unidad comercial.', 'paq', TRUE),
('XRO', 'Rollo', 'Material enrollado en forma cilíndrica.', 'rollo', TRUE),
('SET', 'Conjunto', 'Juego o kit de artículos vendidos juntos.', 'kit', TRUE),
('PR', 'Par', 'Dos artículos iguales o complementarios.', 'par', TRUE),
('DZN', 'Docena', 'Grupo de doce piezas.', 'doc', FALSE)
ON CONFLICT (clave) DO UPDATE SET
    nombre = EXCLUDED.nombre,
    descripcion = EXCLUDED.descripcion,
    simbolo = EXCLUDED.simbolo,
    uso_frecuente = EXCLUDED.uso_frecuente;

INSERT INTO public.sat_clave_prod_serv (clave, descripcion, palabras_similares, categoria_interna, uso_frecuente) VALUES
('01010101', 'No existe en el catálogo', 'genérico otros varios sin clasificar', 'General', TRUE),
('27111700', 'Llaves inglesas y de tuerca / Herramientas manuales', 'desarmador pinzas martillo llave herramientas ferretería', 'Ferretería y Herramientas', TRUE),
('27112700', 'Herramientas mecánicas / Taladros y sierras', 'taladro esmeriladora rotomartillo sierra eléctrica', 'Ferretería y Herramientas', TRUE),
('31161500', 'Tornillos, pernos y tuercas', 'tornillería pija tuerca arandela clavo taquete', 'Ferretería y Herramientas', TRUE),
('31201500', 'Cintas adhesivas', 'cinta canela masking tape aislar empaque', 'Ferretería y Herramientas', TRUE),
('31211500', 'Pinturas y recubrimientos', 'pintura vinílica esmalte brocha rodillo solvente', 'Ferretería y Herramientas', TRUE),
('44121600', 'Suministros de escritorio y papelería', 'pluma bolígrafo engrapadora folder carpeta clips', 'Papelería y Oficina', TRUE),
('14111500', 'Papel de imprenta y escritura', 'hojas blancas papel bond carta oficio libreta cuaderno', 'Papelería y Oficina', TRUE),
('44103100', 'Suministros de impresora y tóner', 'tóner cartucho tinta impresora láser', 'Papelería y Oficina', TRUE),
('43211500', 'Computadoras y laptops', 'pc laptop escritorio equipo cómputo workstation', 'Electrónica y Cómputo', TRUE),
('43211700', 'Periféricos y accesorios de cómputo', 'mouse teclado monitor lector código barras webcam', 'Electrónica y Cómputo', TRUE),
('43201800', 'Dispositivos de almacenamiento y redes', 'ssd memoria usb disco duro router switch cable utp', 'Electrónica y Cómputo', TRUE),
('26121600', 'Cables y alambres eléctricos', 'cable eléctrico extensión multicontacto calibre thw', 'Electrónica y Cómputo', TRUE),
('47131800', 'Soluciones de limpieza y desinfección', 'cloro detergente jabón líquido desinfectante sanitizante', 'Limpieza e Higiene', TRUE),
('47131600', 'Escobas, trapeadores y cepillos', 'escoba trapeador jerga cubeta recogedor fibra', 'Limpieza e Higiene', TRUE),
('14111700', 'Productos de papel higiénico y toallas', 'papel higiénico servilletas toalla manos sanitas', 'Limpieza e Higiene', TRUE),
('50202300', 'Bebidas no alcohólicas', 'agua embotellada refresco jugo café bebida', 'Alimentos y Bebidas', TRUE),
('50192700', 'Alimentos preparados y botanas', 'botana galletas snack alimentos despensa', 'Alimentos y Bebidas', TRUE),
('25172500', 'Llantas y cámaras para vehículos', 'llanta neumático rin automóvil camión', 'Refacciones y Autopartes', TRUE),
('15121500', 'Aceites y lubricantes automotrices', 'aceite motor anticongelante líquido frenos grasa', 'Refacciones y Autopartes', TRUE),
('25173100', 'Filtros y repuestos automotrices', 'filtro aceite aire bujía balata batería acumulador', 'Refacciones y Autopartes', TRUE),
('81111500', 'Servicios de ingeniería o soporte técnico TI', 'soporte mantenimiento software instalación red', 'Servicios Generales', TRUE),
('72101500', 'Servicios de mantenimiento y reparación general', 'reparación mantenimiento instalación mano de obra', 'Servicios Generales', TRUE),
('78102200', 'Servicios de mensajería y fletes locales', 'envío flete entrega paquetería logística', 'Servicios Generales', TRUE)
ON CONFLICT (clave) DO UPDATE SET
    descripcion = EXCLUDED.descripcion,
    palabras_similares = EXCLUDED.palabras_similares,
    categoria_interna = EXCLUDED.categoria_interna,
    uso_frecuente = EXCLUDED.uso_frecuente;

INSERT INTO public.sat_categorias_internas (nombre, clave_prod_serv_sugerida, clave_unidad_sugerida, descripcion) VALUES
('Ferretería y Herramientas', '27111700', 'H87', 'Herramientas, tornillería, pinturas y material eléctrico.'),
('Papelería y Oficina', '44121600', 'H87', 'Artículos de escritorio, papel bond, tóner y consumibles.'),
('Electrónica y Cómputo', '43211700', 'H87', 'Equipos de cómputo, periféricos, redes y cableado.'),
('Limpieza e Higiene', '47131800', 'LTR', 'Químicos de limpieza, jarciería y papel institucional.'),
('Alimentos y Bebidas', '50202300', 'H87', 'Abarrotes, bebidas e insumos de cafetería.'),
('Refacciones y Autopartes', '25173100', 'H87', 'Lubricantes, filtros, llantas y refacciones automotrices.'),
('Servicios Generales', '72101500', 'E48', 'Servicios técnicos, mantenimiento, fletes y mano de obra.'),
('General', '01010101', 'H87', 'Productos diversos sin categoría específica.')
ON CONFLICT (nombre) DO UPDATE SET
    clave_prod_serv_sugerida = EXCLUDED.clave_prod_serv_sugerida,
    clave_unidad_sugerida = EXCLUDED.clave_unidad_sugerida,
    descripcion = EXCLUDED.descripcion;
