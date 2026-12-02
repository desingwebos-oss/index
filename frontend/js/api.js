/* ============================================================================
 * NexusERP SAT - Cliente API Seguro (Sin caché de respuestas)
 * ============================================================================ */

window.NexusAPI = (() => {
  const baseUrl = () => window.NEXUS_CONFIG.API_BASE_URL;

  async function request(path, options = {}) {
    const token = window.NexusAuth.getToken();
    if (!token) {
      throw new Error("Sesión no iniciada.");
    }

    const headers = {
      Authorization: `Bearer ${token}`,
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {})
    };

    const res = await fetch(`${baseUrl()}${path}`, {
      ...options,
      cache: "no-store",
      headers
    });

    if (res.status === 401) {
      window.NexusAuth.clearMemorySession();
      window.dispatchEvent(new CustomEvent("nexus:session-expired"));
      throw new Error("Tu sesión ha expirado. Inicia sesión nuevamente.");
    }

    if (options.responseType === "blob") {
      if (!res.ok) {
        const errText = await res.text();
        throw new Error(errText || "Error al descargar el archivo.");
      }
      const disposition = res.headers.get("Content-Disposition") || "";
      return { blob: await res.blob(), disposition };
    }

    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(
        typeof data.detail === "string"
          ? data.detail
          : data.detail?.message || "Error al procesar la solicitud."
      );
      err.status = res.status;
      err.detail = data.detail;
      throw err;
    }
    return data;
  }

  return Object.freeze({
    get: (path) => request(path, { method: "GET" }),
    post: (path, body) => request(path, { method: "POST", body: JSON.stringify(body) }),
    blob: (path) => request(path, { method: "GET", responseType: "blob" })
  });
})();
