import { Routes } from '@angular/router';

export const SUPPLY_ROUTES: Routes = [
  { path: '', title: 'IMPORCON — Abastecimiento', loadComponent: () => import('./supply.component').then(m => m.SupplyComponent) },
  { path: 'pedidos/:id/importar-excel', title: 'IMPORCON — Confirmación del pedido', loadComponent: () => import('./excel-import/excel-import.component').then(m => m.ExcelImportComponent) },
  { path: 'pedidos/:id/recepcion', title: 'IMPORCON — Recepción', loadComponent: () => import('./reception/reception.component').then(m => m.ReceptionComponent) },
  { path: 'pedidos/:id', title: 'IMPORCON — Detalle del pedido', loadComponent: () => import('./pedido-detail/pedido-detail.component').then(m => m.PedidoDetailComponent) },
];
