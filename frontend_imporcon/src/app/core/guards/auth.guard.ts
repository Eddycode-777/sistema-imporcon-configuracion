import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { TokenService } from '../services/token.service';
import { environment } from '../../../environments/environment';

/**
 * Guard de autenticación (funcional, estilo Angular 17+).
 * Protege las rutas que requieren sesión activa.
 *
 * En desarrollo con `environment.devBypassAuth = true` inyecta
 * automáticamente un usuario mock para previsualizar el diseño
 * sin necesitar el backend activo.
 *
 * ⚠️ El bypass solo aplica cuando production = false.
 */
export const authGuard: CanActivateFn = () => {
  const tokenService = inject(TokenService);
  const router       = inject(Router);

  // ── Bypass de desarrollo (SOLO en entorno no-producción) ─────────────────
  if (!environment.production && environment.devBypassAuth) {
    if (!tokenService.tieneSesion()) {
      // Inyecta sesión mock para previsualización del diseño
      tokenService.guardarSesion('dev-mock-token', environment.devUser);
    }
    return true;
  }

  // ── Flujo normal de autenticación ─────────────────────────────────────────
  if (tokenService.tieneSesion()) {
    return true;
  }

  // Sin sesión → redirigir al login
  return router.createUrlTree(['/login']);
};
