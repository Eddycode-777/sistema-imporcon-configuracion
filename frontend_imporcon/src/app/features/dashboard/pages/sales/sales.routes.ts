import { Routes } from '@angular/router';
import { roleGuard } from '../../../../core/guards/role.guard';
export const SALES_ROUTES:Routes=[
  {path:'',redirectTo:'pedidos',pathMatch:'full'},
  {path:'ventas',title:'IMPORCON — Ventas',canActivate:[roleGuard(['ADMINISTRADOR','ENCARGADO'])],loadComponent:()=>import('./sales-list/sales-list.component').then(m=>m.SalesListComponent)},
  {path:'nueva-venta',title:'IMPORCON — Nueva venta',canActivate:[roleGuard('ADMINISTRADOR')],loadComponent:()=>import('./sale-form/sale-form.component').then(m=>m.SaleFormComponent)},
  {path:'consultar-producto',title:'IMPORCON — Consultar producto',loadComponent:()=>import('./product-lookup/product-lookup.component').then(m=>m.ProductLookupComponent)},
  {path:'ventas/:id',title:'IMPORCON — Detalle de venta',canActivate:[roleGuard(['ADMINISTRADOR','ENCARGADO'])],loadComponent:()=>import('./sale-detail/sale-detail.component').then(m=>m.SaleDetailComponent)},
  {path:'cobros',title:'IMPORCON — Cobros y saldos',canActivate:[roleGuard('ADMINISTRADOR')],loadComponent:()=>import('./payments/payments.component').then(m=>m.PaymentsComponent)},
  {path:'pedidos',title:'IMPORCON — Pedidos de venta',loadComponent:()=>import('./orders/orders.component').then(m=>m.OrdersComponent)},
  {path:'pedidos/:id',title:'IMPORCON — Detalle del pedido',loadComponent:()=>import('./order-detail/order-detail.component').then(m=>m.OrderDetailComponent)},
  {path:'preparacion',title:'IMPORCON — Preparación de pedidos',loadComponent:()=>import('./preparation/preparation.component').then(m=>m.PreparationComponent)},
  {path:'preparacion/:id',title:'IMPORCON — Preparar pedido',loadComponent:()=>import('./preparation/preparation.component').then(m=>m.PreparationComponent)},
];
