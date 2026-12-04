/**
 * Modelos de datos del módulo de autenticación.
 * Reflejan los DTOs y respuestas del backend (apps/security).
 */

// ── Requests ──────────────────────────────────────────────────────────────────

export interface LoginRequest {
  username: string;
  contrasena: string;
  captcha_token: string;
  recordarme: boolean;
}

export interface VerificarOtpRequest {
  id_usuario: number;
  codigo_otp: string;   // Campo exacto que espera VerificarOTPLoginSerializer
  recordarme: boolean;
}

export interface SolicitarRecuperacionRequest {
  email: string;
  captcha_token: string;
}

// Coincide exactamente con CambiarContrasenaRecuperacionSerializer del backend
export interface CambiarPasswordRecuperacionRequest {
  email: string;
  codigo_otp: string;
  nueva_contrasena: string;
  confirmar_contrasena: string;
}

// ── Responses ─────────────────────────────────────────────────────────────────

export interface LoginResponse {
  requiere_otp: boolean;
  
  // Campos si requiere_otp === true
  id_usuario?: number;
  email_enmascarado?: string;
  expira_en_minutos?: number;

  // Campos si requiere_otp === false
  username?: string;
  nombre_completo?: string;
  nombre_rol?: 'ADMINISTRADOR' | 'ENCARGADO' | 'AUXILIAR';
  access_token?: string;
  requiere_cambio_password?: boolean;
}

export interface SesionResponse {
  id_usuario: number;
  username: string;
  nombre_completo: string;
  nombre_rol: 'ADMINISTRADOR' | 'ENCARGADO' | 'AUXILIAR';
  requiere_cambio_password: boolean;
  access_token: string;
}

export interface RefrescarTokenResponse {
  access_token: string;
  expira_en_segundos: number;
}

// ── Estado de sesión en memoria ───────────────────────────────────────────────

export interface UsuarioSesion {
  id_usuario: number;
  username: string;
  nombre_completo: string;
  nombre_rol: 'ADMINISTRADOR' | 'ENCARGADO' | 'AUXILIAR';
}
