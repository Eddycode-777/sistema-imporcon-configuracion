export type ClasificacionCliente = 'nuevo' | 'fijo';
export type EstadoCreditoCliente = 'habilitado' | 'suspendido';

export interface Cliente {
  id_cliente: number;
  nombre_completo: string;
  nombre_negocio: string;
  ci: string;
  telefono: string;
  correo: string;
  referencia_nombre: string;
  referencia_telefono: string;
  referencia_relacion: string;
  clasificacion: ClasificacionCliente;
  estado_credito: EstadoCreditoCliente;
  limite_creditos_activos: number;
  limite_credito_bs: string;
  observaciones: string;
  activo: boolean;
  fecha_creacion: string;
  fecha_actualizacion: string;
}

export interface EstadoIntegracionCliente {
  estado: 'no_disponible' | 'pendiente_revision' | 'disponible';
  mensaje: string;
}

export interface DetalleCliente extends Cliente {
  integraciones: {
    compras: EstadoIntegracionCliente;
    creditos_y_abonos: EstadoIntegracionCliente;
    saldo: EstadoIntegracionCliente;
  };
}

export interface MetricasClientes {
  activos: number;
  fijos: number;
  credito_habilitado: number;
}

export interface ListaClientes {
  resultados: Cliente[];
  total: number;
  pagina: number;
  tamano_pagina: number;
  total_paginas: number;
  metricas: MetricasClientes;
}

export interface ClientePayload {
  nombre_completo: string;
  nombre_negocio: string;
  ci: string;
  telefono: string;
  correo: string;
  referencia_nombre: string;
  referencia_telefono: string;
  referencia_relacion: string;
  clasificacion: ClasificacionCliente;
  observaciones: string;
}

export interface ConfiguracionDescuentosClientes {
  nuevo: string;
  fijo: string;
  maximo: string;
  version: string;
}
