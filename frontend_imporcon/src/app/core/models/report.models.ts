export type TipoReporte = 'ventas' | 'inventario' | 'cuentas_por_cobrar' | 'abastecimiento';
export type FormatoReporte = 'pdf' | 'excel';
export type VistaInventario = 'existencias' | 'movimientos';

export interface PaginacionReporte {
  pagina: number;
  tamano_pagina: number;
  total: number;
  total_paginas: number;
}

export interface ReporteRespuesta<T, R> {
  resumen: R;
  resultados: T[];
  paginacion: PaginacionReporte;
  filtros?: { fecha_desde: string; fecha_hasta: string };
}

export interface VentaReporte {
  id_venta: number;
  codigo: string;
  cliente_id: number;
  cliente: string;
  fecha_confirmacion: string;
  condicion_pago: 'contado' | 'credito';
  subtotal_bruto: string;
  descuento: string;
  total_neto: string;
  cantidad_lineas: number;
  unidades_base: number;
}

export interface ResumenVentas {
  cantidad_ventas: number;
  subtotal_bruto: string;
  descuentos: string;
  total_neto: string;
  total_contado: string;
  total_credito: string;
}

export interface ProductoMasVendido {
  producto_id: number;
  producto: string;
  cantidad_base: number;
  monto: string;
}

export interface ReporteVentasRespuesta extends ReporteRespuesta<VentaReporte, ResumenVentas> {
  productos_mas_vendidos: ProductoMasVendido[];
}

export interface UbicacionReporte {
  id_ubicacion: number;
  nombre: string;
  referencia: string;
}

export interface ExistenciaReporte {
  producto_id: number;
  producto: string;
  categoria: string;
  unidad_base: string;
  saldo_base: number | null;
  stock_minimo_base: number | null;
  estado_stock: 'normal' | 'bajo_minimo' | 'agotado' | 'sin_apertura';
  ubicaciones: Array<UbicacionReporte | string>;
}

export interface ResumenExistencias {
  total_productos: number;
  sin_apertura: number;
  agotados: number;
  bajo_minimo: number;
}

export interface MovimientoReporte {
  movimiento_id: number;
  fecha: string;
  tipo: string;
  direccion: 'entrada' | 'salida';
  producto_id: number;
  producto: string;
  presentacion: string;
  cantidad_presentacion: number;
  cantidad_base: number;
  referencia: string;
  motivo: string;
  responsable: string;
}

export interface ResumenMovimientos {
  cantidad_movimientos: number;
  entradas_base: number;
  salidas_base: number;
}

export type ReporteInventarioRespuesta =
  | (ReporteRespuesta<ExistenciaReporte, ResumenExistencias> & { vista: 'existencias' })
  | (ReporteRespuesta<MovimientoReporte, ResumenMovimientos> & { vista: 'movimientos' });

export interface CuentaPorCobrarReporte {
  plan_id: number;
  venta_id: number;
  venta: string;
  cliente_id: number;
  cliente: string;
  total_financiado: string;
  total_pagado: string;
  saldo: string;
  saldo_vencido: string;
  cuotas_vencidas: number;
  proximo_vencimiento: string | null;
  estado: 'vigente' | 'vencida';
}

export interface ResumenCobranza {
  creditos_activos: number;
  deuda_total: string;
  deuda_vencida: string;
}

export interface ReporteCobranzaRespuesta extends ReporteRespuesta<CuentaPorCobrarReporte, ResumenCobranza> {
  fecha_corte: string;
}

export interface AbastecimientoReporte {
  pedido_id: number;
  pedido: string;
  estado: string;
  fecha_creacion: string;
  destino: string;
  agente: string;
  lineas_planificadas: number;
  lineas_embarcadas: number;
  lineas_en_bodega: number;
  lineas_no_entregadas: number;
  total_rmb: string;
  total_fob_usd: string;
  contenedor: string | null;
  fecha_estimada_llegada: string | null;
  estado_recepcion: string | null;
  incidencias_vigentes: number;
  incidencias_pendientes: number;
}

export interface ResumenAbastecimiento {
  total_pedidos: number;
  en_planificacion: number;
  en_gestion: number;
  confirmados: number;
  cancelados: number;
  en_transito: number;
}

export type ReporteAbastecimientoRespuesta = ReporteRespuesta<AbastecimientoReporte, ResumenAbastecimiento>;

export type ParametroReporte = string | number | boolean | null | undefined;
export type FiltrosReporte = Record<string, ParametroReporte>;
