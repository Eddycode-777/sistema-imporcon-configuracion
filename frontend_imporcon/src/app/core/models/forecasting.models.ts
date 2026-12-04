export interface FamiliaPredictiva {
  id_familia_predictiva: number;
  codigo: string;
  nombre: string;
  descripcion: string;
  activa: boolean;
}

export interface ModeloPredictivoDisponible {
  familia: string;
  transformacion: 'original' | 'log1p';
  fecha_corte: string;
  estado: string;
  origen_datos: string;
  regresores: string[];
  wape: string | null;
  sesgo: string | null;
}

export interface SolicitudPlanificacionPronostico {
  fecha_estimada_llegada: string;
  semanas_cobertura: number;
  familias: string[];
}

export interface PronosticoSemanal {
  semana: string;
  demanda_estimada: number;
  limite_inferior: number;
  limite_superior: number;
}

export interface PronosticoFamiliaPlanificacion {
  familia: string;
  demanda_hasta_llegada: number;
  demanda_cobertura: number;
  limite_inferior: number;
  limite_superior: number;
  estado_modelo: string;
  transformacion: 'original' | 'log1p';
  advertencias: string[];
  pronosticos_hasta_llegada: PronosticoSemanal[];
  pronosticos_cobertura: PronosticoSemanal[];
}

export interface ResultadoPlanificacionPronostico {
  fecha_estimada_llegada: string;
  fecha_inicio_pronostico: string;
  fecha_inicio_cobertura: string;
  semanas_hasta_llegada: number;
  semanas_cobertura: number;
  resultados: PronosticoFamiliaPlanificacion[];
}

export interface ParticipacionProductoManual {
  producto_id: number;
  porcentaje: number;
}

export interface DistribucionManualFamilia {
  familia: string;
  participaciones: ParticipacionProductoManual[];
}

export interface SolicitudNecesidadCompra extends SolicitudPlanificacionPronostico {
  distribuciones_manuales?: DistribucionManualFamilia[];
}

export interface DistribucionProductoCompra {
  producto_id: number;
  codigo_interno: string;
  nombre: string;
  ventas_comparables: number;
  producto_nuevo_sin_historial: boolean;
  participacion_porcentual: string | null;
  cantidad_objetivo_base: number | null;
  presentacion_id: number;
  presentacion_nombre: string;
  factor_base: number;
  cantidad_presentaciones: number | null;
  cantidad_compra_base: number | null;
  excedente_empaque_base: number | null;
}

export type EstadoCalculoCompra =
  | 'calculada'
  | 'datos_incompletos'
  | 'requiere_distribucion_manual'
  | 'sin_productos';

export interface RecomendacionCompraFamilia {
  familia: string;
  demanda_hasta_llegada: number;
  demanda_cobertura: number;
  limite_inferior_cobertura: number;
  limite_superior_cobertura: number;
  stock_fisico: number | null;
  cantidad_reservada: number;
  stock_disponible: number | null;
  stock_minimo: number;
  ingresos_antes_llegada: number;
  ingresos_durante_cobertura: number;
  stock_proyectado_llegada: number | null;
  necesidad_recomendada_base: number | null;
  estado_modelo: string;
  estado_calculo: EstadoCalculoCompra;
  origen_distribucion:
    | 'historial_ventas'
    | 'manual'
    | 'producto_unico'
    | 'pendiente_manual'
    | 'no_disponible';
  suma_participacion: string;
  advertencias: string[];
  productos: DistribucionProductoCompra[];
}

export interface ResultadoNecesidadCompra {
  fecha_estimada_llegada: string;
  fecha_inicio_pronostico: string;
  fecha_inicio_cobertura: string;
  semanas_cobertura: number;
  recomendaciones: RecomendacionCompraFamilia[];
}

export type EscenarioPlanificacion = 'esperado' | 'optimista' | 'conservador';

export interface GuardarPlanificacionCompra extends SolicitudNecesidadCompra {
  escenario: EscenarioPlanificacion;
}

export interface PlanificacionCompraGuardada {
  id_planificacion: number;
  escenario: EscenarioPlanificacion;
  estado: 'guardada' | 'borrador_creado';
  creada_en: string;
  pedido_borrador_id: number | null;
  resultado: ResultadoNecesidadCompra;
}

export interface BorradorPedidoCreado {
  id_planificacion: number;
  id_pedido: number;
  numero_pedido: string;
  estado: 'en_preparacion';
  origen: 'planificacion_predictiva';
  creado_ahora: boolean;
}
