/* ============================================================================
 * NexusERP SAT - Configuración Pública del Cliente PWA
 * Solo contiene endpoints públicos y la Anon Key pública de Supabase.
 * NUNCA colocar SERVICE_ROLE_KEY ni secretos del negocio aquí.
 * ============================================================================ */

window.NEXUS_CONFIG = Object.freeze({
  SUPABASE_URL: "https://TU-PROYECTO.supabase.co",
  SUPABASE_ANON_KEY: "TU_SUPABASE_ANON_KEY_PUBLICA",
  API_BASE_URL: "http://127.0.0.1:8000"
});
