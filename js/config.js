/* ============================================================================
 * NexusERP SAT - Configuración Pública del Cliente PWA
 * Solo contiene endpoints públicos y la Anon Key pública de Supabase.
 * NUNCA colocar SERVICE_ROLE_KEY ni secretos del negocio aquí.
 * ============================================================================ */

window.NEXUS_CONFIG = Object.freeze({
  SUPABASE_URL: "https://rmguwhwsvpytoyzvpmlh.supabase.co",
  SUPABASE_ANON_KEY: "PEGA_AQUI_TU_LLAVE_COMPLETA_sb_publishable",
  API_BASE_URL: "https://index-51fi.onrender.com"
});
