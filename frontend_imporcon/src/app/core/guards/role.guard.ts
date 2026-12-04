import { inject } from '@angular/core';
import { Router, CanActivateFn } from '@angular/router';
import { TokenService } from '../services/token.service';

/**
 * Guard para restringir el acceso a rutas basado en el rol del usuario.
 * Si no tiene permiso, lo dirige al inicio administrativo o a preparación.
 */
export const roleGuard = (requiredRole: string | string[]): CanActivateFn => {
  return () => {
    const tokenService = inject(TokenService);
    const router = inject(Router);

    const user = tokenService.usuarioActual();
    const requiredRoles = Array.isArray(requiredRole) ? requiredRole : [requiredRole];
    if (user && requiredRoles.includes(user.nombre_rol)) {
      return true;
    }

    const destino = user?.nombre_rol === 'ADMINISTRADOR'
      ? '/dashboard/inicio'
      : '/dashboard/ventas/preparacion';
    return router.parseUrl(destino);
  };
};
