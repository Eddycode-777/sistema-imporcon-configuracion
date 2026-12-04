/**
 * dashboard.routes.ts
 * ─────────────────────────────────────────────────────────────────────────────
 * Rutas hijas del módulo Dashboard de IMPORCON.
 *
 * Estructura:
 *   /dashboard              → redirige a /dashboard/inicio
 *   /dashboard/inicio       → OverviewComponent   (página principal con KPIs)
 *   /dashboard/usuarios     → PlaceholderComponent (módulo en construcción)
 *   /dashboard/productos    → CatalogComponent (P1 catálogo, empaques y precios)
 *   /dashboard/importaciones→ PlaceholderComponent
 *   /dashboard/recepcion    → PlaceholderComponent (solo Encargado)
 *   /dashboard/inventario   → PlaceholderComponent
 *   /dashboard/ventas       → PlaceholderComponent
 *   /dashboard/clientes     → PlaceholderComponent
 *   /dashboard/reportes     → PlaceholderComponent
 *   /dashboard/analitica    → PlaceholderComponent (solo Admin)
 *   /dashboard/configuracion→ PlaceholderComponent (solo Admin)
 * ─────────────────────────────────────────────────────────────────────────────
 */

import { Routes } from '@angular/router';
import { roleGuard } from '../../core/guards/role.guard';

export const DASHBOARD_ROUTES: Routes = [
  // Redirección por defecto al inicio
  {
    path: '',
    redirectTo: 'inicio',
    pathMatch: 'full',
  },

  // ── Página principal ────────────────────────────────────────────────────────
  {
    path: 'inicio',
    canActivate: [roleGuard('ADMINISTRADOR')],
    title: 'IMPORCON — Inicio',
    loadComponent: () =>
      import('./pages/overview/overview.component').then((m) => m.OverviewComponent),
  },
  {
    path: 'perfil',
    title: 'IMPORCON — Mi Perfil',
    loadComponent: () =>
      import('./pages/profile/profile.component').then((m) => m.ProfileComponent),
  },
  {
    path: 'sesiones',
    title: 'IMPORCON — Sesiones Activas',
    loadComponent: () =>
      import('./pages/sessions/sessions.component').then((m) => m.SessionsComponent),
  },
  {
    path: 'auditoria',
    canActivate: [roleGuard('ADMINISTRADOR')],
    title: 'IMPORCON — Auditoría',
    loadComponent: () =>
      import('./pages/audit/audit.component').then((m) => m.AuditComponent),
  },
  {
    path: 'politica-seguridad',
    canActivate: [roleGuard('ADMINISTRADOR')],
    title: 'IMPORCON — Política de Seguridad',
    loadComponent: () =>
      import('./pages/security-policy/security-policy.component').then((m) => m.SecurityPolicyComponent),
  },

  // ── Módulos del Administrador ───────────────────────────────────────────────
  {
    path: 'usuarios',
    canActivate: [roleGuard('ADMINISTRADOR')],
    title: 'IMPORCON — Usuarios',
    loadComponent: () =>
      import('./pages/users/users.component').then((m) => m.UsersComponent),
  },
  {
    path: 'productos',
    canActivate: [roleGuard(['ADMINISTRADOR', 'ENCARGADO'])],
    title: 'IMPORCON — Productos',
    loadComponent: () =>
      import('./pages/catalog/catalog.component').then((m) => m.CatalogComponent),
  },
  {
    path: 'importaciones',
    title: 'IMPORCON — Abastecimiento',
    canActivate: [roleGuard('ADMINISTRADOR')],
    loadChildren: () =>
      import('./pages/supply/supply.routes').then((m) => m.SUPPLY_ROUTES),
  },
  {
    path: 'recepcion',
    canActivate: [roleGuard(['ADMINISTRADOR', 'ENCARGADO'])],
    title: 'IMPORCON — Recepción de Mercadería',
    loadComponent: () =>
      import('./pages/placeholder/placeholder.component').then((m) => m.PlaceholderComponent),
  },
  {
    path: 'inventario',
    canActivate: [roleGuard(['ADMINISTRADOR', 'ENCARGADO'])],
    title: 'IMPORCON — Inventario',
    loadComponent: () =>
      import('./pages/inventory/inventory.component').then((m) => m.InventoryComponent),
  },
  {
    path: 'ventas',
    title: 'IMPORCON — Ventas y Despachos',
    loadChildren: () =>
      import('./pages/sales/sales.routes').then((m) => m.SALES_ROUTES),
  },
  {
    path: 'clientes',
    title: 'IMPORCON — Clientes',
    canActivate: [roleGuard('ADMINISTRADOR')],
    loadComponent: () =>
      import('./pages/clients/clients.component').then((m) => m.ClientsComponent),
  },
  {
    path: 'reportes',
    title: 'IMPORCON — Reportes',
    canActivate: [roleGuard('ADMINISTRADOR')],
    loadComponent: () =>
      import('./pages/reports/reports.component').then((m) => m.ReportsComponent),
  },
  {
    path: 'notificaciones',
    title: 'IMPORCON — Historial de notificaciones',
    canActivate: [roleGuard('ADMINISTRADOR')],
    loadComponent: () =>
      import('./pages/notifications/notifications.component').then((m) => m.NotificationsComponent),
  },
  {
    path: 'analitica',
    canActivate: [roleGuard('ADMINISTRADOR')],
    title: 'IMPORCON — Análisis Predictivo',
    loadComponent: () =>
      import('./pages/forecasting/forecasting.component').then((m) => m.ForecastingComponent),
  },
  {
    path: 'configuracion',
    canActivate: [roleGuard('ADMINISTRADOR')],
    title: 'IMPORCON — Configuración',
    loadComponent: () =>
      import('./pages/placeholder/placeholder.component').then((m) => m.PlaceholderComponent),
  },
];
