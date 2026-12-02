/* ============================================================================
 * NexusERP SAT - Configuración Pública del Cliente PWA
 * Solo contiene endpoints públicos y la Anon Key pública de Supabase.
 * NUNCA colocar SERVICE_ROLE_KEY ni secretos del negocio aquí.
 * ============================================================================ */

window.NEXUS_CONFIG = Object.freeze({
  SUPABASE_URL: "https://rmguwhwsvpyteyzvpmlh.supabase.co/rest/v1/",
  SUPABASE_ANON_KEY: "sb_publishable_ZqsNbuq7o7Q7OgGK_8ixBQ_2WSw7T-C",
  API_BASE_URL: "http://127.0.0.1:8000"
});
