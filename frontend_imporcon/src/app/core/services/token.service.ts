import { Injectable, signal } from '@angular/core';
import { UsuarioSesion } from '../models/auth.models';

/**
 * Servicio de gestión del token de sesión.
 *
 * El access_token se guarda ÚNICAMENTE en memoria (variable de clase),
 * nunca en localStorage ni sessionStorage, para prevenir ataques XSS.
 * El refresh_token vive en una cookie HttpOnly que maneja el backend.
 */
@Injectable({ providedIn: 'root' })
export class TokenService {
  private _accessToken: string | null = null;

  // Información del usuario autenticado (disponible en toda la app)
  readonly usuarioActual = signal<UsuarioSesion | null>(null);

  /** Guarda el access token en memoria y el usuario en un signal. */
  guardarSesion(token: string, usuario: UsuarioSesion): void {
    this._accessToken = token;
    this.usuarioActual.set(usuario);
  }

  /** Retorna el access token si existe. */
  obtenerToken(): string | null {
    return this._accessToken;
  }

  /** Retorna true si hay una sesión activa en memoria. */
  tieneSesion(): boolean {
    return this._accessToken !== null;
  }

  /** Limpia el token y los datos del usuario al cerrar sesión. */
  limpiarSesion(): void {
    this._accessToken = null;
    this.usuarioActual.set(null);
  }
}
