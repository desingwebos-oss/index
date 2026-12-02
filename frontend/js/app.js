/* ============================================================================
 * NexusERP SAT - Orquestador Principal PWA (Cero datos persistentes)
 * ============================================================================ */

(() => {
  // Estado volátil únicamente en memoria RAM
  const state = {
    products: [],
    clientsSelector: [],
    clientsAdmin: [],
    suppliersAdmin: [],
    cxc: [],
    cxp: [],
    activeTab: "tab-scanner",
    objectUrls: []
  };

  let deferredInstallPrompt = null;

  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function formatMoney(n) {
    return `$${Number(n || 0).toLocaleString("es-MX", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    })}`;
  }

  function showToast(msg, type = "ok") {
    const toast = $("global-toast");
    toast.textContent = msg;
    toast.className = `toast ${type}`;
    toast.classList.remove("hidden");
    setTimeout(() => toast.classList.add("hidden"), 4200);
  }

  function registerTempUrl(url) {
    state.objectUrls.push(url);
    return url;
  }

  function revokeAllTempUrls() {
    state.objectUrls.forEach((u) => URL.revokeObjectURL(u));
    state.objectUrls = [];
  }

  // Limpia RAM y DOM sin cerrar necesariamente la sesión (botón "Limpiar pantalla")
  function wipeScreenAndVolatileData() {
    window.NexusQRScanner.stopCamera($("qr-video"));
    $("camera-wrapper").classList.add("hidden");
    $("btn-stop-camera").classList.add("hidden");
    $("btn-start-camera").classList.remove("hidden");

    state.products = [];
    state.clientsSelector = [];
    state.clientsAdmin = [];
    state.suppliersAdmin = [];
    state.cxc = [];
    state.cxp = [];
    revokeAllTempUrls();

    $("scan-code-input").value = "";
    $("scan-result-body").innerHTML = "";
    $("scan-result-body").classList.add("hidden");
    $("scan-result-empty").classList.remove("hidden");
    $("scan-status-pill").textContent = "En espera";

    $("inventory-tbody").innerHTML = "";
    $("movements-tbody").innerHTML = "";
    $("cxc-tbody").innerHTML = "";
    $("cxp-tbody").innerHTML = "";
    $("kpi-grid").innerHTML = "";
    $("admin-stock-alerts-tbody").innerHTML = "";
    $("admin-cxp-alerts-tbody").innerHTML = "";
    $("sat-prod-results").innerHTML = "";
    $("fiscal-alert-banner").classList.add("hidden");
    $("credito-check-result").textContent = "";
  }

  // --------------------------------------------------------------------------
  // Autenticación (Email + Teléfono SMS OTP)
  // --------------------------------------------------------------------------
  function setupAuthUI() {
    document.querySelectorAll("[data-auth-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-auth-mode]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const mode = btn.dataset.authMode;
        $("form-login-email").classList.toggle("hidden", mode !== "email");
        $("form-login-phone").classList.toggle("hidden", mode !== "phone");
        $("auth-feedback").textContent = "";
      });
    });

    $("form-login-email").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      $("auth-feedback").textContent = "Verificando sesión...";
      try {
        const profile = await window.NexusAuth.loginWithEmail(
          $("login-email").value,
          $("login-password").value
        );
        $("login-password").value = "";
        await enterWorkspace(profile);
      } catch (err) {
        $("auth-feedback").textContent = err.message;
      }
    });

    $("btn-send-otp").addEventListener("click", async () => {
      $("auth-feedback").textContent = "Enviando código SMS...";
      try {
        await window.NexusAuth.sendPhoneOtp($("login-phone").value);
        $("otp-verify-group").classList.remove("hidden");
        $("auth-feedback").textContent = "Código enviado por SMS. Ingrésalo para continuar.";
      } catch (err) {
        $("auth-feedback").textContent = err.message;
      }
    });

    $("form-login-phone").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      $("auth-feedback").textContent = "Validando código SMS...";
      try {
        const profile = await window.NexusAuth.verifyPhoneOtp(
          $("login-phone").value,
          $("login-otp").value
        );
        $("login-otp").value = "";
        await enterWorkspace(profile);
      } catch (err) {
        $("auth-feedback").textContent = err.message;
      }
    });
  }

  async function enterWorkspace(profile) {
    $("auth-view").classList.add("hidden");
    $("app-shell").classList.remove("hidden");
    $("session-badge").textContent = `${profile.nombre_completo} · ${profile.rol}`;

    const isAdmin = profile.rol === "admin";
    const canOperate = profile.rol === "admin" || profile.rol === "almacen_ventas";

    document.querySelectorAll(".admin-only").forEach((el) => {
      el.classList.toggle("hidden", !isAdmin);
    });
    document.querySelectorAll(".ops-only").forEach((el) => {
      el.classList.toggle("hidden", !canOperate);
    });

    await bootstrapInitialData(profile);
    switchTab("tab-scanner");
  }

  async function bootstrapInitialData(profile) {
    try {
      await Promise.all([
        loadInventory(),
        window.NexusSAT.loadInitialCatalogs(
          $("prod-categoria"),
          $("prod-sat-unidad"),
          $("prod-sat-clave")
        )
      ]);
      if (profile.rol !== "consulta") {
        await Promise.all([loadClientsForSelector(), loadMovements()]);
      }
      if (profile.rol === "admin") {
        await Promise.all([loadAdminCredits(), loadAdminDashboard()]);
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function switchTab(tabId) {
    state.activeTab = tabId;
    document.querySelectorAll(".panel-view").forEach((p) => {
      p.classList.toggle("hidden", p.id !== tabId);
    });
    document.querySelectorAll(".nav-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tabId);
    });
    if (tabId !== "tab-scanner") {
      window.NexusQRScanner.stopCamera($("qr-video"));
      $("camera-wrapper").classList.add("hidden");
      $("btn-stop-camera").classList.add("hidden");
      $("btn-start-camera").classList.remove("hidden");
    }
  }

  // --------------------------------------------------------------------------
  // Módulo 1: Escáner QR y acciones rápidas
  // --------------------------------------------------------------------------
  async function handleScannedCode(code) {
    const clean = String(code || "").trim();
    if (!clean) return;
    $("scan-code-input").value = clean;
    $("scan-status-pill").textContent = "Consultando...";

    try {
      const res = await window.NexusAPI.get(`/api/products/scan/${encodeURIComponent(clean)}`);
      const emptyEl = $("scan-result-empty");
      const bodyEl = $("scan-result-body");
      emptyEl.classList.add("hidden");
      bodyEl.classList.remove("hidden");

      const profile = window.NexusAuth.getProfile();
      const canOperate = profile && profile.rol !== "consulta";

      if (!res.exists) {
        $("scan-status-pill").textContent = "No registrado";
        bodyEl.innerHTML = `
          <div class="alert-banner">
            <strong>Producto no encontrado:</strong> <code>${escapeHtml(clean)}</code>
          </div>
          ${canOperate ? `<div style="margin-top:0.85rem;">
            <button type="button" id="btn-quick-register" class="btn btn-primary">Dar de Alta con este QR / SKU</button>
          </div>` : ""}
        `;
        if (canOperate) {
          $("btn-quick-register").addEventListener("click", () => {
            $("prod-qr").value = clean;
            $("prod-sku").value = clean;
            switchTab("tab-inventory");
          });
        }
        return;
      }

      const p = res.product;
      $("scan-status-pill").textContent = p.bajo_minimo ? "Stock bajo mínimo" : "Disponible";
      bodyEl.innerHTML = `
        <h3>${escapeHtml(p.nombre)}</h3>
        <p class="hint-text">SKU: <strong>${escapeHtml(p.sku)}</strong> · SAT: ${escapeHtml(p.clave_prod_serv)} / ${escapeHtml(p.clave_unidad)}</p>
        <div class="scan-detail-grid">
          <div class="metric-mini"><span>Stock Total</span><strong>${p.stock_total}</strong></div>
          <div class="metric-mini"><span>Facturado</span><strong>${p.stock_facturado}</strong></div>
          <div class="metric-mini"><span>Sin Factura</span><strong>${p.stock_interno}</strong></div>
          <div class="metric-mini"><span>Precio Venta</span><strong>${formatMoney(p.precio_venta)}</strong></div>
          <div class="metric-mini"><span>Ubicación</span><strong>${escapeHtml(p.ubicacion)}</strong></div>
        </div>
        <div class="inline-form">
          ${canOperate ? `<button type="button" id="btn-scan-entrada" class="btn btn-primary">Registrar Entrada</button>` : ""}
          ${canOperate ? `<button type="button" id="btn-scan-salida" class="btn btn-secondary">Registrar Salida</button>` : ""}
          <button type="button" id="btn-scan-label" class="btn btn-ghost">Etiqueta QR</button>
        </div>
      `;

      if (canOperate) {
        $("btn-scan-entrada").addEventListener("click", () => prefillMovementFromScan(p, "entrada_compra"));
        $("btn-scan-salida").addEventListener("click", () => prefillMovementFromScan(p, "salida_venta"));
      }
      $("btn-scan-label").addEventListener("click", () => openQrLabelModal(p));
    } catch (err) {
      $("scan-status-pill").textContent = "Error";
      showToast(err.message, "error");
    }
  }

  function prefillMovementFromScan(product, tipo) {
    switchTab("tab-movements");
    $("mov-producto").value = product.id;
    $("mov-tipo").value = tipo;
    $("mov-precio").value = product.precio_venta;
    updateMovementFormSections();
  }

  async function openQrLabelModal(product) {
    try {
      const { blob } = await window.NexusAPI.blob(`/api/qr/${product.id}/label`);
      const url = registerTempUrl(URL.createObjectURL(blob));
      $("modal-title").textContent = `Etiqueta QR — ${product.sku}`;
      $("modal-body").innerHTML = `
        <img src="${url}" alt="Etiqueta QR ${escapeHtml(product.sku)}" style="width:100%;border-radius:8px;border:1px solid #cbd5e1;" />
        <div class="inline-form" style="margin-top:0.85rem;">
          <a href="${url}" download="etiqueta-${escapeHtml(product.sku)}.png" class="btn btn-secondary">Descargar PNG</a>
          <button type="button" id="btn-print-label" class="btn btn-primary">Imprimir etiqueta</button>
        </div>
      `;
      $("btn-print-label").addEventListener("click", () => {
        const w = window.open("", "_blank", "width=700,height=420");
        if (w) {
          w.document.write(`<img src="${url}" onload="window.print();window.close();" style="max-width:100%;" />`);
        }
      });
      $("app-modal").showModal();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // --------------------------------------------------------------------------
  // Módulo 2: Inventario y Alta SAT
  // --------------------------------------------------------------------------
  async function loadInventory(query = "") {
    const res = await window.NexusAPI.get(`/api/products?q=${encodeURIComponent(query)}`);
    state.products = res.items || [];
    renderInventoryTable();
    renderProductSelector();
  }

  function renderInventoryTable() {
    const tbody = $("inventory-tbody");
    tbody.innerHTML = "";
    state.products.forEach((p) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${escapeHtml(p.sku)}</strong><br><small>${escapeHtml(p.qr_token)}</small></td>
        <td>${escapeHtml(p.nombre)}<br><small>${escapeHtml(p.ubicacion)}</small></td>
        <td>${escapeHtml(p.clave_prod_serv)}<br><small>${escapeHtml(p.clave_unidad)}</small></td>
        <td>${p.stock_facturado}</td>
        <td>${p.stock_interno}</td>
        <td>${formatMoney(p.precio_venta)}</td>
        <td><button type="button" class="btn btn-ghost btn-label-row">QR</button></td>
      `;
      tr.querySelector(".btn-label-row").addEventListener("click", () => openQrLabelModal(p));
      tbody.appendChild(tr);
    });
  }

  function renderProductSelector() {
    const sel = $("mov-producto");
    const prev = sel.value;
    sel.innerHTML = "";
    state.products.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = `${p.sku} — ${p.nombre} (Fact: ${p.stock_facturado} | Int: ${p.stock_interno})`;
      sel.appendChild(opt);
    });
    if (prev) sel.value = prev;
  }

  // --------------------------------------------------------------------------
  // Módulo 3: Movimientos (Con/Sin factura y Créditos)
  // --------------------------------------------------------------------------
  function updateMovementFormSections() {
    const tipo = $("mov-tipo").value;
    const isCompra = tipo === "entrada_compra" || tipo === "ajuste_positivo";
    const isVenta = tipo === "salida_venta" || tipo === "ajuste_negativo";
    const isCredito = $("mov-es-credito").checked;
    const fiscal = $("mov-tipo-fiscal").value;

    $("mov-fiscal-compra-group").classList.toggle("hidden", !isCompra);
    $("mov-uuid-group").classList.toggle("hidden", !(isCompra && fiscal === "con_factura"));
    $("mov-venta-group").classList.toggle("hidden", !isVenta);
    $("mov-credito-cliente-wrap").classList.toggle("hidden", !(isVenta && isCredito));
    $("mov-credito-proveedor-wrap").classList.toggle("hidden", !(isCompra && isCredito));
  }

  async function loadClientsForSelector() {
    const res = await window.NexusAPI.get("/api/credits/clientes/selector");
    state.clientsSelector = res.items || [];
    const sel = $("mov-cliente");
    sel.innerHTML = "<option value=''>-- Selecciona cliente --</option>";
    state.clientsSelector.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.id;
      opt.textContent = c.nombre_razon_social;
      sel.appendChild(opt);
    });
  }

  async function loadMovements() {
    const res = await window.NexusAPI.get("/api/movements?limit=25");
    const tbody = $("movements-tbody");
    tbody.innerHTML = "";
    (res.items || []).forEach((m) => {
      const prodName = m.productos?.nombre || m.producto_id;
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${new Date(m.created_at).toLocaleString("es-MX", { dateStyle: "short", timeStyle: "short" })}</td>
        <td>${escapeHtml(prodName)}</td>
        <td>${escapeHtml(m.tipo_movimiento)}</td>
        <td><span class="badge ${m.tipo_fiscal === "con_factura" ? "ok" : "warning"}">${m.tipo_fiscal === "con_factura" ? "Con factura" : "Sin factura"}</span></td>
        <td>${m.cantidad}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  // --------------------------------------------------------------------------
  // Módulo 4 y 5: Créditos y Panel Admin + Exportaciones UTF-8
  // --------------------------------------------------------------------------
  async function loadAdminCredits() {
    const [cxcRes, cxpRes, supRes] = await Promise.all([
      window.NexusAPI.get("/api/credits/cxc"),
      window.NexusAPI.get("/api/credits/cxp"),
      window.NexusAPI.get("/api/credits/proveedores")
    ]);
    state.cxc = cxcRes.items || [];
    state.cxp = cxpRes.items || [];
    state.suppliersAdmin = supRes.items || [];

    const provSel = $("mov-proveedor");
    provSel.innerHTML = "<option value=''>-- Selecciona proveedor --</option>";
    state.suppliersAdmin.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.nombre_razon_social;
      provSel.appendChild(opt);
    });

    const cxcBody = $("cxc-tbody");
    cxcBody.innerHTML = "";
    state.cxc.forEach((r) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${escapeHtml(r.cliente_nombre)}</td>
        <td>${escapeHtml(r.fecha_vencimiento)}</td>
        <td>${formatMoney(r.saldo_pendiente)}</td>
        <td><span class="badge ${escapeHtml(r.nivel)}">${escapeHtml(r.semaforo)}</span></td>
        <td>${r.saldo_pendiente > 0 ? `<button type="button" class="btn btn-ghost btn-abono-cxc">Abonar</button>` : "—"}</td>
      `;
      if (r.saldo_pendiente > 0) {
        tr.querySelector(".btn-abono-cxc").addEventListener("click", () => openAbonoModal("cxc", r));
      }
      cxcBody.appendChild(tr);
    });

    const cxpBody = $("cxp-tbody");
    cxpBody.innerHTML = "";
    state.cxp.forEach((r) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${escapeHtml(r.proveedor_nombre)}</td>
        <td>${r.tipo_fiscal === "con_factura" ? "Con factura" : "Sin factura"}</td>
        <td>${escapeHtml(r.fecha_vencimiento)}</td>
        <td>${formatMoney(r.saldo_pendiente)}</td>
        <td><span class="badge ${escapeHtml(r.nivel)}">${escapeHtml(r.semaforo)}</span></td>
        <td>${r.saldo_pendiente > 0 ? `<button type="button" class="btn btn-ghost btn-abono-cxp">Abonar</button>` : "—"}</td>
      `;
      if (r.saldo_pendiente > 0) {
        tr.querySelector(".btn-abono-cxp").addEventListener("click", () => openAbonoModal("cxp", r));
      }
      cxpBody.appendChild(tr);
    });
  }

  function openAbonoModal(kind, cuenta) {
    $("modal-title").textContent = kind === "cxc" ? "Registrar Abono de Cliente" : "Registrar Pago a Proveedor";
    $("modal-body").innerHTML = `
      <form id="form-abono-modal" class="stack-form">
        <p class="hint-text">Saldo pendiente actual: <strong>${formatMoney(cuenta.saldo_pendiente)}</strong></p>
        <label>Monto del abono (MXN) *
          <input type="number" id="abono-monto" step="0.01" min="0.01" max="${cuenta.saldo_pendiente}" value="${cuenta.saldo_pendiente}" required />
        </label>
        <label>Método de pago
          <select id="abono-metodo">
            <option value="Transferencia">Transferencia SPEI</option>
            <option value="Efectivo">Efectivo</option>
            <option value="Tarjeta">Tarjeta</option>
            <option value="Cheque">Cheque</option>
          </select>
        </label>
        <label>Referencia
          <input type="text" id="abono-ref" placeholder="Folio o referencia bancaria" />
        </label>
        <button type="submit" class="btn btn-primary">Aplicar abono</button>
      </form>
    `;
    $("form-abono-modal").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        await window.NexusAPI.post(`/api/credits/${kind}/${cuenta.id}/abono`, {
          monto: Number($("abono-monto").value),
          metodo_pago: $("abono-metodo").value,
          referencia: $("abono-ref").value
        });
        $("app-modal").close();
        showToast("Abono registrado correctamente.");
        await Promise.all([loadAdminCredits(), loadAdminDashboard()]);
      } catch (err) {
        showToast(err.message, "error");
      }
    });
    $("app-modal").showModal();
  }

  function openCreateEntityModal(type) {
    const isClient = type === "cliente";
    $("modal-title").textContent = isClient ? "Nuevo Cliente con Crédito" : "Nuevo Proveedor";
    $("modal-body").innerHTML = isClient
      ? `
        <form id="form-entity-modal" class="stack-form">
          <label>Nombre o Razón Social *<input type="text" id="ent-nombre" required /></label>
          <div class="form-row">
            <label>RFC<input type="text" id="ent-rfc" value="XAXX010101000" maxlength="13" /></label>
            <label>Teléfono<input type="text" id="ent-tel" /></label>
          </div>
          <div class="form-row">
            <label>Límite de crédito (MXN)<input type="number" id="ent-limite" min="0" step="100" value="10000" /></label>
            <label>Días de plazo<input type="number" id="ent-plazo" min="0" value="15" /></label>
          </div>
          <button type="submit" class="btn btn-primary">Guardar cliente</button>
        </form>`
      : `
        <form id="form-entity-modal" class="stack-form">
          <label>Nombre o Razón Social *<input type="text" id="ent-nombre" required /></label>
          <div class="form-row">
            <label>RFC<input type="text" id="ent-rfc" maxlength="13" /></label>
            <label>Teléfono<input type="text" id="ent-tel" /></label>
          </div>
          <label>Días de plazo por defecto<input type="number" id="ent-plazo" min="0" value="30" /></label>
          <button type="submit" class="btn btn-primary">Guardar proveedor</button>
        </form>`;

    $("form-entity-modal").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        if (isClient) {
          await window.NexusAPI.post("/api/credits/clientes", {
            nombre_razon_social: $("ent-nombre").value,
            rfc: $("ent-rfc").value || "XAXX010101000",
            telefono: $("ent-tel").value,
            limite_credito: Number($("ent-limite").value),
            dias_plazo: Number($("ent-plazo").value)
          });
          await loadClientsForSelector();
        } else {
          await window.NexusAPI.post("/api/credits/proveedores", {
            nombre_razon_social: $("ent-nombre").value,
            rfc: $("ent-rfc").value,
            telefono: $("ent-tel").value,
            dias_plazo_default: Number($("ent-plazo").value)
          });
        }
        $("app-modal").close();
        showToast(isClient ? "Cliente guardado." : "Proveedor guardado.");
        await loadAdminCredits();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
    $("app-modal").showModal();
  }

  async function loadAdminDashboard() {
    const data = await window.NexusAPI.get("/api/admin/dashboard");
    const k = data.kpis;
    $("kpi-grid").innerHTML = `
      <div class="kpi-card"><span>Inventario Facturado (Costo)</span><strong>${formatMoney(k.valor_inventario_facturado)}</strong></div>
      <div class="kpi-card"><span>Inventario Sin Factura</span><strong>${formatMoney(k.valor_inventario_interno)}</strong></div>
      <div class="kpi-card"><span>Valor Total a Venta</span><strong>${formatMoney(k.valor_venta_total)}</strong></div>
      <div class="kpi-card"><span>Cartera por Cobrar (CxC)</span><strong>${formatMoney(k.total_por_cobrar)}</strong></div>
      <div class="kpi-card"><span>CxC Vencida</span><strong style="color:#dc2626">${formatMoney(k.total_cxc_vencido)}</strong></div>
      <div class="kpi-card"><span>Deuda Proveedores (CxP)</span><strong>${formatMoney(k.total_por_pagar)}</strong></div>
    `;

    const stockBody = $("admin-stock-alerts-tbody");
    stockBody.innerHTML = (data.alertas_stock || [])
      .map((a) => `<tr><td>${escapeHtml(a.sku)}</td><td>${escapeHtml(a.nombre)}</td><td>${a.stock_total}</td><td>${a.stock_minimo}</td></tr>`)
      .join("") || `<tr><td colspan="4">Sin alertas de stock mínimo.</td></tr>`;

    const cxpBody = $("admin-cxp-alerts-tbody");
    cxpBody.innerHTML = (data.alertas_proveedores || [])
      .map((p) => `<tr><td>${escapeHtml(p.proveedor_nombre)}</td><td>${p.tipo_fiscal === "con_factura" ? "Con factura" : "Sin factura"}</td><td>${escapeHtml(p.fecha_vencimiento)}</td><td>${formatMoney(p.saldo_pendiente)}</td></tr>`)
      .join("") || `<tr><td colspan="4">Sin pagos próximos o vencidos.</td></tr>`;
  }

  async function downloadProtectedReport(endpoint, fallbackName) {
    try {
      const { blob } = await window.NexusAPI.blob(endpoint);
      const url = registerTempUrl(URL.createObjectURL(blob));
      const a = document.createElement("a");
      a.href = url;
      a.download = fallbackName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      showToast("Reporte descargado en formato UTF-8.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  // --------------------------------------------------------------------------
  // Eventos globales e inicialización PWA
  // --------------------------------------------------------------------------
  function setupWorkspaceListeners() {
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    $("btn-clear-screen").addEventListener("click", () => {
      wipeScreenAndVolatileData();
      showToast("Pantalla y memoria temporal limpiadas.");
    });

    $("btn-logout").addEventListener("click", async () => {
      wipeScreenAndVolatileData();
      window.NexusSAT.clearMemory();
      await window.NexusAuth.signOut();
      $("app-shell").classList.add("hidden");
      $("auth-view").classList.remove("hidden");
    });

    window.addEventListener("nexus:session-expired", () => {
      wipeScreenAndVolatileData();
      $("app-shell").classList.add("hidden");
      $("auth-view").classList.remove("hidden");
      $("auth-feedback").textContent = "Sesión expirada. Ingresa nuevamente.";
    });

    // Escáner QR Cámara + Manual + USB HID
    $("btn-start-camera").addEventListener("click", async () => {
      try {
        $("camera-wrapper").classList.remove("hidden");
        $("btn-stop-camera").classList.remove("hidden");
        $("btn-start-camera").classList.add("hidden");
        await window.NexusQRScanner.startCamera($("qr-video"), handleScannedCode);
      } catch (err) {
        $("camera-wrapper").classList.add("hidden");
        $("btn-stop-camera").classList.add("hidden");
        $("btn-start-camera").classList.remove("hidden");
        showToast(err.message, "error");
      }
    });

    $("btn-stop-camera").addEventListener("click", () => {
      window.NexusQRScanner.stopCamera($("qr-video"));
      $("camera-wrapper").classList.add("hidden");
      $("btn-stop-camera").classList.add("hidden");
      $("btn-start-camera").classList.remove("hidden");
    });

    $("form-manual-scan").addEventListener("submit", (ev) => {
      ev.preventDefault();
      handleScannedCode($("scan-code-input").value);
    });

    window.NexusQRScanner.attachUsbKeyboardScanner(
      () => window.NexusAuth.isAuthenticated() && state.activeTab === "tab-scanner",
      handleScannedCode
    );

    // Inventario y SAT
    $("btn-search-inventory").addEventListener("click", () => loadInventory($("inventory-search").value));
    $("prod-categoria").addEventListener("change", () => {
      window.NexusSAT.applyCategorySuggestion(
        $("prod-categoria").value,
        $("prod-sat-clave"),
        $("prod-sat-unidad")
      );
    });
    window.NexusSAT.bindProductSearch($("sat-prod-search"), $("sat-prod-results"), $("prod-sat-clave"));

    $("form-create-product").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const costoVal = $("prod-costo-inicial").value;
        await window.NexusAPI.post("/api/products", {
          sku: $("prod-sku").value,
          qr_token: $("prod-qr").value || null,
          nombre: $("prod-nombre").value,
          categoria_interna: $("prod-categoria").value,
          clave_prod_serv: $("prod-sat-clave").value,
          clave_unidad: $("prod-sat-unidad").value,
          precio_venta: Number($("prod-precio").value),
          ubicacion: $("prod-ubicacion").value,
          stock_minimo: Number($("prod-minimo").value || 5),
          costo_inicial: costoVal ? Number(costoVal) : null
        });
        ev.target.reset();
        showToast("Producto dado de alta con clave SAT.");
        await loadInventory();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    // Movimientos
    $("mov-producto").addEventListener("change", () => {
      const selected = state.products.find((p) => p.id === $("mov-producto").value);
      if (selected) $("mov-precio").value = selected.precio_venta;
    });
    $("mov-tipo").addEventListener("change", updateMovementFormSections);
    $("mov-tipo-fiscal").addEventListener("change", updateMovementFormSections);
    $("mov-es-credito").addEventListener("change", updateMovementFormSections);
    $("btn-refresh-movements").addEventListener("click", loadMovements);

    $("btn-validar-credito").addEventListener("click", async () => {
      const clienteId = $("mov-cliente").value;
      const monto = Number($("mov-cantidad").value || 0) * Number($("mov-precio").value || 0);
      if (!clienteId || monto <= 0) {
        $("credito-check-result").textContent = "Selecciona cliente y captura cantidad/precio > 0.";
        return;
      }
      try {
        const res = await window.NexusAPI.get(
          `/api/credits/validar-venta?cliente_id=${encodeURIComponent(clienteId)}&monto=${monto}`
        );
        $("credito-check-result").textContent = `${res.aprobado ? "✔ AUTORIZADO:" : "✖ BLOQUEADO:"} ${res.motivo}`;
      } catch (err) {
        $("credito-check-result").textContent = err.message;
      }
    });

    $("form-movement").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      $("fiscal-alert-banner").classList.add("hidden");
      try {
        await window.NexusAPI.post("/api/movements", {
          producto_id: $("mov-producto").value,
          tipo_movimiento: $("mov-tipo").value,
          tipo_fiscal: $("mov-tipo-fiscal").value,
          cantidad: Number($("mov-cantidad").value),
          precio_unitario: Number($("mov-precio").value || 0),
          costo_unitario: Number($("mov-costo").value || 0),
          folio_fiscal_uuid: $("mov-uuid").value,
          requiere_factura_venta: $("mov-requiere-factura").checked,
          forzar_venta_sin_factura: $("mov-forzar-sin-factura").checked,
          es_credito: $("mov-es-credito").checked,
          cliente_id: $("mov-cliente").value || null,
          proveedor_id: $("mov-proveedor").value || null,
          notas: $("mov-notas").value
        });
        $("mov-forzar-sin-factura").checked = false;
        showToast("Movimiento registrado de forma atómica.");
        await Promise.all([loadInventory(), loadMovements()]);
        if (window.NexusAuth.getProfile()?.rol === "admin") {
          await Promise.all([loadAdminCredits(), loadAdminDashboard()]);
        }
      } catch (err) {
        if (err.status === 409 && err.detail?.code === "FISCAL_STOCK_ALERT") {
          $("fiscal-alert-text").textContent = err.detail.message;
          $("fiscal-alert-banner").classList.remove("hidden");
        }
        showToast(err.message, "error");
      }
    });

    // Créditos & Admin
    $("btn-open-cliente-modal").addEventListener("click", () => openCreateEntityModal("cliente"));
    $("btn-open-proveedor-modal").addEventListener("click", () => openCreateEntityModal("proveedor"));
    $("btn-refresh-admin").addEventListener("click", loadAdminDashboard);
    $("btn-export-excel").addEventListener("click", () =>
      downloadProtectedReport("/api/admin/export/excel", "NexusERP_Reporte_Ejecutivo.xlsx")
    );
    $("btn-export-pdf").addEventListener("click", () =>
      downloadProtectedReport("/api/admin/export/pdf", "NexusERP_Reporte_Ejecutivo.pdf")
    );
    $("modal-close").addEventListener("click", () => $("app-modal").close());
  }

  function setupPWA() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    }
    window.addEventListener("beforeinstallprompt", (ev) => {
      ev.preventDefault();
      deferredInstallPrompt = ev;
      $("btn-install-pwa").classList.remove("hidden");
    });
    $("btn-install-pwa").addEventListener("click", async () => {
      if (!deferredInstallPrompt) return;
      deferredInstallPrompt.prompt();
      await deferredInstallPrompt.userChoice;
      deferredInstallPrompt = null;
      $("btn-install-pwa").classList.add("hidden");
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    setupAuthUI();
    setupWorkspaceListeners();
    setupPWA();
    updateMovementFormSections();
  });
})();
