import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { Observable, tap } from 'rxjs';

import { environment } from '../../../environments/environment';
import { TokenService } from './token.service';
import {
  LoginRequest, LoginResponse,
  VerificarOtpRequest, SesionResponse,
  RefrescarTokenResponse,
  SolicitarRecuperacionRequest, CambiarPasswordRecuperacionRequest
} from '../models/auth.models';

/**
 * Servicio de autenticación.
 * Centraliza todas las llamadas HTTP al módulo /api/security/auth/ del backend.
 */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http   = inject(HttpClient);
  private readonly router = inject(Router);
  private readonly token  = inject(TokenService);

  private readonly base = `${environment.apiUrl}/security/auth`;

  /**
   * Fase 1 del login: valida credenciales y envía OTP al correo.
   * Retorna el id_usuario y email enmascarado para la pantalla OTP.
   */
  iniciarSesion(dto: LoginRequest): Observable<LoginResponse> {
    return this.http.post<LoginResponse>(`${this.base}/login/`, dto, {
      withCredentials: true,
    });
  }

  /**
   * Fase 2 del login: valida el OTP y obtiene los tokens de sesión.
   * Guarda el access_token en memoria y el refresh_token llega como cookie HttpOnly.
   */
  verificarOtp(dto: VerificarOtpRequest): Observable<SesionResponse> {
    return this.http.post<SesionResponse>(`${this.base}/verificar-otp/`, dto, {
      withCredentials: true,
    }).pipe(
      tap((res) => {
        this.token.guardarSesion(res.access_token, {
          id_usuario:      res.id_usuario,
          username:        res.username,
          nombre_completo: res.nombre_completo,
          nombre_rol:      res.nombre_rol,
        });
      }),
    );
  }

  /**
   * Renueva el access token usando el refresh token de la cookie.
   * Llamado automáticamente por el interceptor al recibir un 401.
   */
  refrescarToken(): Observable<RefrescarTokenResponse> {
    return this.http.post<RefrescarTokenResponse>(`${this.base}/refresh/`, {}, {
      withCredentials: true,
    }).pipe(
      tap((res) => {
        // Solo actualizamos el token; los datos del usuario no cambian
        const usuario = this.token.usuarioActual();
        if (usuario) {
          this.token.guardarSesion(res.access_token, usuario);
        }
      }),
    );
  }

  /** Cierra la sesión: revoca el refresh token en el backend y limpia la memoria. */
  cerrarSesion(): Observable<unknown> {
    return this.http.post(`${this.base}/logout/`, {}, { withCredentials: true }).pipe(
      tap(() => {
        this.token.limpiarSesion();
        this.router.navigate(['/login']);
      }),
    );
  }

  /** Solicita un enlace/código de recuperación al correo del usuario. */
  solicitarRecuperacionPassword(dto: SolicitarRecuperacionRequest): Observable<unknown> {
    return this.http.post(`${this.base}/recuperar-password/`, dto);
  }

  /** Establece una nueva contraseña usando el token enviado al correo. */
  cambiarPasswordRecuperacion(dto: CambiarPasswordRecuperacionRequest): Observable<unknown> {
    return this.http.post(`${this.base}/cambiar-password-recuperacion/`, dto);
  }
}
