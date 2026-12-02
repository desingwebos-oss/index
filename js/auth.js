/* ============================================================================
 * NexusERP SAT - Autenticación en Memoria RAM (Cero almacenamiento local)
 * Soporta Correo + Contraseña y Teléfono + SMS OTP vía Supabase Auth REST.
 * PROHIBIDO usar localStorage, sessionStorage o IndexedDB.
 * ============================================================================ */

window.NexusAuth = (() => {
  // Estado privado exclusivo en memoria RAM (desaparece al cerrar o limpiar)
  let _accessToken = null;
  let _refreshToken = null;
  let _profile = null;

  const cfg = () => window.NEXUS_CONFIG;

  function _headers() {
    return {
      apikey: cfg().SUPABASE_ANON_KEY,
      "Content-Type": "application/json"
    };
  }

  async function loginWithEmail(email, password) {
    const res = await fetch(`${cfg().SUPABASE_URL}/auth/v1/token?grant_type=password`, {
      method: "POST",
      cache: "no-store",
      headers: _headers(),
      body: JSON.stringify({ email: email.trim(), password })
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error_description || data.msg || "Credenciales incorrectas.");
    }
    _accessToken = data.access_token;
    _refreshToken = data.refresh_token;
    return await fetchMyProfile();
  }

  async function sendPhoneOtp(phone) {
    const res = await fetch(`${cfg().SUPABASE_URL}/auth/v1/otp`, {
      method: "POST",
      cache: "no-store",
      headers: _headers(),
      body: JSON.stringify({ phone: phone.trim() })
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.msg || data.error_description || "No se pudo enviar el SMS OTP.");
    }
    return true;
  }

  async function verifyPhoneOtp(phone, token) {
    const res = await fetch(`${cfg().SUPABASE_URL}/auth/v1/verify`, {
      method: "POST",
      cache: "no-store",
      headers: _headers(),
      body: JSON.stringify({
        phone: phone.trim(),
        token: token.trim(),
        type: "sms"
      })
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error_description || data.msg || "Código OTP inválido.");
    }
    _accessToken = data.access_token;
    _refreshToken = data.refresh_token;
    return await fetchMyProfile();
  }

  async function fetchMyProfile() {
    const res = await fetch(`${cfg().API_BASE_URL}/api/auth/me`, {
      method: "GET",
      cache: "no-store",
      headers: { Authorization: `Bearer ${_accessToken}` }
    });
    const data = await res.json();
    if (!res.ok) {
      clearMemorySession();
      throw new Error(data.detail || "No se pudo validar tu perfil operativo.");
    }
    _profile = data;
    return _profile;
  }

  async function signOut() {
    const token = _accessToken;
    clearMemorySession();
    if (token) {
      try {
        await fetch(`${cfg().SUPABASE_URL}/auth/v1/logout`, {
          method: "POST",
          cache: "no-store",
          headers: {
            apikey: cfg().SUPABASE_ANON_KEY,
            Authorization: `Bearer ${token}`
          }
        });
      } catch (_) {
        // Ignorar errores de red al revocar; la memoria local ya fue limpiada
      }
    }
  }

  function clearMemorySession() {
    _accessToken = null;
    _refreshToken = null;
    _profile = null;
  }

  function getToken() {
    return _accessToken;
  }

  function getProfile() {
    return _profile ? { ..._profile } : null;
  }

  function isAuthenticated() {
    return Boolean(_accessToken && _profile);
  }

  return Object.freeze({
    loginWithEmail,
    sendPhoneOtp,
    verifyPhoneOtp,
    signOut,
    clearMemorySession,
    getToken,
    getProfile,
    isAuthenticated
  });
})();
