import { inject } from '@angular/core';
import { HttpInterceptorFn, HttpRequest, HttpHandlerFn, HttpErrorResponse } from '@angular/common/http';
import { Router } from '@angular/router';
import { catchError, switchMap, throwError } from 'rxjs';

import { TokenService } from '../services/token.service';
import { AuthService } from '../services/auth.service';

/**
 * Interceptor de autenticación (funcional, estilo Angular 17+).
 *
 * 1. Añade el header `Authorization: Bearer <token>` a cada request.
 * 2. Si recibe un 401, intenta renovar el token (refresh).
 * 3. Si el refresh también falla, redirige al login.
 */
export const authInterceptor: HttpInterceptorFn = (
  req: HttpRequest<unknown>,
  next: HttpHandlerFn,
) => {
  const tokenService = inject(TokenService);
  const router       = inject(Router);

  // Clonar el request añadiendo el token si existe
  const reqConToken = agregarToken(req, tokenService.obtenerToken());

  return next(reqConToken).pipe(
    catchError((error: HttpErrorResponse) => {
      // Solo intentar refresh en 401 y si no es la propia ruta de refresh/login
      const esRutaPublica = req.url.includes('/auth/login') ||
                            req.url.includes('/auth/refresh') ||
                            req.url.includes('/auth/verificar-otp') ||
                            req.url.includes('/auth/recuperar-password');

      if (error.status === 401 && !esRutaPublica) {
        // Inyección dinámica para evitar dependencia circular
        const authService = inject(AuthService);

        return authService.refrescarToken().pipe(
          switchMap((res) => {
            // Reintentar el request original con el nuevo token
            return next(agregarToken(req, res.access_token));
          }),
          catchError(() => {
            // Refresh falló → sesión expirada → ir al login
            tokenService.limpiarSesion();
            router.navigate(['/login']);
            return throwError(() => error);
          }),
        );
      }

      return throwError(() => error);
    }),
  );
};

function agregarToken(req: HttpRequest<unknown>, token: string | null): HttpRequest<unknown> {
  if (!token) return req;
  return req.clone({
    setHeaders: { Authorization: `Bearer ${token}` },
  });
}
