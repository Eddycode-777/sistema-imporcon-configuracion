import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { TokenService } from '../services/token.service';

/**
 * Guard para rutas públicas (ej. Login, OTP).
 * Evita que un usuario que ya tiene sesión activa vuelva a ver la pantalla de login.
 * Si ya está logueado, lo redirige automáticamente al dashboard.
 */
export const noAuthGuard: CanActivateFn = () => {
  const tokenService = inject(TokenService);
  const router       = inject(Router);

  if (tokenService.tieneSesion()) {
    // Ya está logueado → pa' adentro al dashboard
    return router.createUrlTree(['/dashboard']);
  }

  // Sin sesión → puede pasar a la vista pública (login/otp)
  return true;
};
