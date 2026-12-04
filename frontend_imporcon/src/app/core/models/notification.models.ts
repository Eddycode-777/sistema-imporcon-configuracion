export type NivelNotificacion = 'info' | 'advertencia' | 'critica';

export interface Notificacion {
  id_notificacion: number;
  tipo: 'stock_bajo' | 'producto_agotado' | 'pedido_preparado' | 'cuota_vencida' | 'llegada_proxima';
  nivel: NivelNotificacion;
  titulo: string;
  mensaje: string;
  ruta: string;
  datos: Record<string, unknown>;
  leida: boolean;
  vigente: boolean;
  fecha_creacion: string;
  fecha_leida: string | null;
}

export interface RespuestaNotificaciones {
  resultados: Notificacion[];
  paginacion: { pagina: number; tamano_pagina: number; total: number; total_paginas: number };
}
