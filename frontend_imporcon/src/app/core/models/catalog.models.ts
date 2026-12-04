export interface CategoriaCatalogo {
  id_categoria: number;
  nombre: string;
  categoria_padre_id?: number | null;
  categoria_padre_nombre?: string | null;
  activa: boolean;
  fecha_creacion?: string | null;
}

export interface FotoProducto {
  id_foto: number;
  archivo_url: string;
  es_principal: boolean;
  orden: number;
}

export interface PresentacionProducto {
  id_presentacion: number;
  producto_id: number;
  nombre: string;
  presentacion_contenida_id?: number | null;
  presentacion_contenida_nombre?: string | null;
  cantidad_contenida: number;
  equivalencia_base?: number | null;
  precio_lista_bs?: string | null;
  activa: boolean;
  es_base: boolean;
  codigo_estado: 'pendiente' | string;
  codigo_vigente?: CodigoPresentacion | null;
  fecha_creacion?: string | null;
  fecha_actualizacion?: string | null;
}

export interface CodigoPresentacion {
  id_codigo: number;
  presentacion_id?: number;
  producto_id?: number;
  producto_codigo_interno?: string;
  producto_nombre?: string;
  producto_activo?: boolean;
  presentacion_nombre?: string;
  presentacion_activa?: boolean;
  valor: string;
  simbologia: 'ean13' | 'code128';
  origen: 'gtin_autorizado' | 'interno_generado';
  estado: 'vigente' | 'retirado';
  emitido: boolean;
  fecha_creacion?: string | null;
  fecha_primera_emision?: string | null;
  fecha_retiro?: string | null;
  motivo_retiro?: string;
  advertencia?: string;
}

export interface IdentificacionEscaneada extends Omit<CodigoPresentacion, 'id_codigo' | 'simbologia' | 'origen'> {
  id_codigo: number | null;
  simbologia: 'ean13' | 'code128' | 'interno';
  origen: 'gtin_autorizado' | 'interno_generado' | 'codigo_empresa';
  tipo_identificacion: 'codigo_presentacion' | 'codigo_producto';
}

export interface IdentificacionCatalogo {
  producto_id: number;
  producto_codigo_interno: string;
  producto_nombre: string;
  producto_activo: boolean;
  categoria_nombre: string;
  presentacion_id: number;
  presentacion_nombre: string;
  presentacion_activa: boolean;
  es_base: boolean;
  contenido: string;
  codigo?: CodigoPresentacion | null;
  codigo_estado: 'pendiente' | 'vigente';
}

export interface GtinAutorizado {
  id_gtin: number;
  valor: string;
  estado: 'disponible' | 'asignado' | 'retirado';
  procedencia: string;
  referencia: string;
  codigo_asignado_id?: number | null;
  presentacion_id?: number | null;
  producto_nombre?: string;
  presentacion_nombre?: string;
  fecha_registro?: string | null;
  fecha_asignacion?: string | null;
}

export interface ProductoCatalogo {
  id_producto: number;
  codigo_interno: string;
  nombre: string;
  categoria_id: number;
  categoria_nombre: string;
  categoria_padre_id?: number | null;
  categoria_padre_nombre?: string | null;
  familia_predictiva_id?: number | null;
  familia_predictiva_codigo?: string | null;
  familia_predictiva_nombre?: string | null;
  descripcion?: string;
  foto_principal_url?: string;
  fotos_galeria?: string[];
  activo: boolean;
  fecha_creacion?: string | null;
  fecha_actualizacion?: string | null;
  presentacion_base?: PresentacionProducto | null;
  presentaciones?: PresentacionProducto[];
  fotos?: FotoProducto[];
  total_presentaciones: number;
  etiquetas: string[];
}

export interface CrearProductoCatalogo {
  nombre: string;
  categoria_id: number;
  presentacion_base: string;
  descripcion?: string;
  familia_predictiva_id?: number | null;
  foto_principal_url?: string;
  etiquetas?: string[];
  activo?: boolean;
}

export interface PedidoCatalogacion { id_pedido:number; numero_pedido:string; estado:string; nota_destino?:string|null; contenedor?:string|null; total_detalles:number; }
export interface VinculoCatalogacion { id_vinculo:number; producto_id:number; producto_nombre:string; presentacion_id:number; presentacion_nombre:string; cantidad_referencia_base?:string|null; contexto_conversion:Record<string,unknown>; marca?:string; tiene_ingreso?:boolean; }
export interface IngresoPendienteCatalogo { id_vinculo:number; producto_id:number; producto_nombre:string; presentacion_id:number; presentacion_nombre:string; cantidad_referencia_base:string|null; id_linea:number; descripcion_linea:string; cantidad_pedido:string; unidad_pedido:string|null; id_pedido:number; numero_pedido:string; }
export interface DetalleAbastecimientoCatalogo { id_linea:number; pedido_id:number; descripcion:string; codigo_item_excel?:string|null; proveedor?:string|null; cantidad:string; unidad_texto?:string|null; estado_cumplimiento:'embarcada'|'en_bodega'|'no_entregada'; cartones?:string|null; grupo_carton_id?:number|null; precio_fob_usd?:string|null; precio_rmb?:string|null; marca_catalogo:string; catalogacion?:{id_catalogacion:number;estado:string;requiere_desglose?:boolean;vinculos:VinculoCatalogacion[]}|null; recepcion?:any; }
