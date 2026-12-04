import { Component, inject, input } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { CommonModule } from '@angular/common';

/**
 * Componente genérico "En Construcción" para módulos pendientes de implementar.
 * Recibe el nombre del módulo por query param o lo detecta de la URL.
 */
@Component({
  selector: 'app-placeholder',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './placeholder.component.html',
  styleUrls: ['./placeholder.component.scss'],
})
export class PlaceholderComponent {
  private readonly route = inject(ActivatedRoute);

  /** Mapa de rutas a metadatos de cada módulo */
  private readonly moduloMeta: Record<string, { label: string; icono: string; color: string; desc: string }> = {
    usuarios:       { label: 'Usuarios',            icono: 'bxs-user-detail',    color: 'azul',    desc: 'Gestión de usuarios, roles y permisos del sistema.' },
    productos:      { label: 'Productos y Catálogo', icono: 'bxs-box',            color: 'violeta',  desc: 'Productos, categorías, variantes, códigos de barras y precios.' },
    importaciones:  { label: 'Importaciones',        icono: 'bxs-ship',           color: 'azul',    desc: 'Proveedores, cotizaciones, órdenes de compra y contenedores.' },
    recepcion:      { label: 'Recepción de Mercadería',icono: 'bx-package',       color: 'verde',   desc: 'Verificar contenedores y registrar faltantes o dañados.' },
    inventario:     { label: 'Inventario',           icono: 'bxs-layer',          color: 'verde',   desc: 'Stock, ubicaciones, movimientos, ajustes y trazabilidad.' },
    ventas:         { label: 'Ventas y Despachos',   icono: 'bxs-cart-alt',       color: 'ambar',   desc: 'Pedidos, ventas, pagos y notas de venta.' },
    clientes:       { label: 'Clientes',             icono: 'bxs-group',          color: 'ambar',   desc: 'Registro de clientes, créditos, saldos pendientes e historial.' },
    reportes:       { label: 'Reportes',             icono: 'bxs-bar-chart-alt-2',color: 'azul',    desc: 'Stock, ventas, importaciones. Exportación a PDF y Excel.' },
    analitica:      { label: 'Análisis Predictivo',  icono: 'bxs-analyse',        color: 'violeta', desc: 'Tendencias y recomendaciones de reabastecimiento con IA.' },
    configuracion:  { label: 'Configuración',        icono: 'bxs-cog',            color: 'gris',    desc: 'Parámetros del sistema y alertas de stock mínimo.' },
  };

  get meta() {
    const segmento = this.route.snapshot.url[0]?.path ?? '';
    return this.moduloMeta[segmento] ?? {
      label:  segmento.charAt(0).toUpperCase() + segmento.slice(1),
      icono:  'bxs-widget',
      color:  'azul',
      desc:   'Módulo en construcción.',
    };
  }
}
