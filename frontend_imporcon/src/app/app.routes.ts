/**
 * app.routes.ts
 * ─────────────────────────────────────────────────────────────────────────────
 * Rutas raíz de la aplicación IMPORCON.
 * Todas las rutas del dashboard son hijas y se cargan con lazy loading.
 * ─────────────────────────────────────────────────────────────────────────────
 */

import { Routes } from '@angular/router';
import { authGuard } from './core/guards/auth.guard';
import { noAuthGuard } from './core/guards/no-auth.guard';

export const routes: Routes = [
  // Redirigir raíz al login
  { path: '', redirectTo: 'login', pathMatch: 'full' },

  // ── Rutas públicas (autenticación) ─────────────────────────────────────────
  {
    path: 'login',
    canActivate: [noAuthGuard],
    title: 'IMPORCON — Iniciar Sesión',
    loadComponent: () =>
      import('./features/auth/login/login.component').then((m) => m.LoginComponent),
  },
  {
    path: 'verificar-otp',
    canActivate: [noAuthGuard],
    title: 'IMPORCON — Verificar OTP',
    loadComponent: () =>
      import('./features/auth/otp/otp.component').then((m) => m.OtpComponent),
  },
  {
    path: 'recuperar-password',
    canActivate: [noAuthGuard],
    title: 'IMPORCON — Recuperar Contraseña',
    loadComponent: () =>
      import('./features/auth/recovery/forgot-password/forgot-password.component').then((m) => m.ForgotPasswordComponent),
  },
  {
    path: 'cambiar-password',
    canActivate: [noAuthGuard],
    title: 'IMPORCON — Nueva Contraseña',
    loadComponent: () =>
      import('./features/auth/recovery/reset-password/reset-password.component').then((m) => m.ResetPasswordComponent),
  },
  {
    // Ruta pública: el enlace del correo de invitación aterriza aquí.
    // No lleva guard porque el usuario aún no tiene sesión al activar.
    path: 'activar-cuenta',
    title: 'IMPORCON — Activar Cuenta',
    loadComponent: () =>
      import('./features/auth/activate-account/activate-account.component').then((m) => m.ActivateAccountComponent),
  },
  {
    path: 'cotizacion/formulario/:token',
    title: 'IMPORCON — Responder cotización',
    loadComponent: () =>
      import('./features/public/cotizacion-formulario/cotizacion-formulario.component').then(
        (m) => m.CotizacionFormularioComponent,
      ),
  },
  {
    path: 'confirmacion/:token',
    title: 'IMPORCON — Confirmación de compra',
    loadComponent: () =>
      import('./features/public/confirmacion-compra/confirmacion-compra.component').then(
        (m) => m.ConfirmacionCompraComponent,
      ),
  },

  // ── Rutas protegidas: Dashboard (requieren sesión activa) ─────────────────
  {
    path: 'dashboard',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/dashboard/dashboard.component').then((m) => m.DashboardComponent),
    // Rutas hijas cargadas desde dashboard.routes.ts
    loadChildren: () =>
      import('./features/dashboard/dashboard.routes').then((m) => m.DASHBOARD_ROUTES),
  },

  // Ruta comodín: redirige al login
  { path: '**', redirectTo: 'login' },
];
