/* ============================================================================
 * NexusERP SAT - Buscador Rápido del Catálogo SAT (CFDI 4.0)
 * ============================================================================ */

window.NexusSAT = (() => {
  let _categories = [];
  let _debounceTimer = null;

  async function loadInitialCatalogs(catSelectEl, unitSelectEl, claveInputEl) {
    const [catRes, unitRes] = await Promise.all([
      window.NexusAPI.get("/api/sat/categorias"),
      window.NexusAPI.get("/api/sat/unidades")
    ]);

    _categories = catRes.items || [];
    catSelectEl.innerHTML = "";
    _categories.forEach((cat) => {
      const opt = document.createElement("option");
      opt.value = cat.nombre;
      opt.textContent = `${cat.nombre} (${cat.clave_prod_serv_sugerida})`;
      catSelectEl.appendChild(opt);
    });

    unitSelectEl.innerHTML = "";
    (unitRes.items || []).forEach((u) => {
      const opt = document.createElement("option");
      opt.value = u.clave;
      opt.textContent = `${u.clave} — ${u.nombre}`;
      unitSelectEl.appendChild(opt);
    });

    applyCategorySuggestion(catSelectEl.value, claveInputEl, unitSelectEl);
  }

  function applyCategorySuggestion(categoryName, claveInputEl, unitSelectEl) {
    const found = _categories.find((c) => c.nombre === categoryName);
    if (!found) return;
    if (found.clave_prod_serv_sugerida) {
      claveInputEl.value = found.clave_prod_serv_sugerida;
    }
    if (found.clave_unidad_sugerida) {
      unitSelectEl.value = found.clave_unidad_sugerida;
    }
  }

  function bindProductSearch(searchInputEl, resultsContainerEl, claveTargetEl) {
    searchInputEl.addEventListener("input", () => {
      clearTimeout(_debounceTimer);
      const q = searchInputEl.value.trim();
      _debounceTimer = setTimeout(async () => {
        if (q.length < 2) {
          resultsContainerEl.innerHTML = "";
          return;
        }
        try {
          const res = await window.NexusAPI.get(`/api/sat/productos?q=${encodeURIComponent(q)}`);
          resultsContainerEl.innerHTML = "";
          (res.items || []).forEach((item) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "sat-option";
            btn.textContent = `${item.clave} — ${item.descripcion} [${item.categoria_interna}]`;
            btn.addEventListener("click", () => {
              claveTargetEl.value = item.clave;
              resultsContainerEl.innerHTML = "";
              searchInputEl.value = `${item.clave} (${item.descripcion})`;
            });
            resultsContainerEl.appendChild(btn);
          });
        } catch (_) {
          resultsContainerEl.innerHTML = "";
        }
      }, 240);
    });
  }

  function clearMemory() {
    _categories = [];
  }

  return Object.freeze({
    loadInitialCatalogs,
    applyCategorySuggestion,
    bindProductSearch,
    clearMemory
  });
})();
