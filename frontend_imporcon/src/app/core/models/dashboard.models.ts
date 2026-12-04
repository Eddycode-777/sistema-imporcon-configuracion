export type PeriodoDashboard = 'hoy'|'7d'|'mes'|'6m';
export interface DashboardAdminResumen {
  periodo:PeriodoDashboard;actualizado_en:string;
  kpis:{ventas:{monto:string;cantidad:number;variacion:number|null};preparacion:{total:number;atrasados:number};inventario:{stock_bajo:number;agotados:number};cobros:{total:string;vencida:string;cuotas_vencidas:number};importaciones:{en_transito:number;recepciones_pendientes:number}};
  serie_ventas:Array<{clave:string;etiqueta:string;monto:string;ventas:number}>;
  ventas_por_condicion:Array<{condicion:'contado'|'credito';etiqueta:string;monto:string;cantidad:number;porcentaje:number}>;
  productos_mas_vendidos:Array<{producto_id:number;nombre:string;cantidad:number;monto:string}>;
  importaciones:{estados:{en_preparacion:number;en_gestion_con_agente:number;confirmado:number};en_transito:number;recepciones_pendientes:number;cotizaciones_pendientes:number;incidencias_pendientes:number;proxima_llegada:{pedido_id:number;pedido:string;contenedor:string;buque:string;fecha_estimada:string;dias_restantes:number}|null};
  alertas:Array<{nivel:'critica'|'advertencia';titulo:string;cantidad:number;ruta:string}>;
  pedidos_prioritarios:Array<{id_pedido:number;codigo:string;cliente:string;estado:string;fecha_entrega:string|null;atrasado:boolean;progreso:number}>;
  inventario:{stock_bajo:number;agotados:number;productos_criticos:Array<{producto_id:number;nombre:string;saldo:number;minimo:number|null}>;casos_pendientes:number;sin_ubicacion:number;sin_precio:number;pendientes_catalogacion:number};
  ventas_recientes:Array<{id_venta:number;codigo:string;cliente__nombre_completo:string;condicion_pago:string;total_neto:string;fecha_confirmacion:string}>;
}
