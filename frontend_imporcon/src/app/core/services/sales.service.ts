import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { ConfirmarVentaPayload, ConsultaProductoCodigo, CrearPlanPagoPayload, DeudaCliente, GuardarPedidoPayload, OpcionesPedidos, OpcionesVentas, PaginaPedidos, PaginaVentas, Pago, PedidoVenta, PlanPago, RegistrarPagoPayload, Venta } from '../models/sales.models';

@Injectable({ providedIn: 'root' })
export class SalesService {
  private readonly http=inject(HttpClient); private readonly base=`${environment.apiUrl}/sales`;
  listar(f:{q?:string;estado?:string;pagina?:number;tamano?:number}={}):Observable<PaginaPedidos>{let p=new HttpParams().set('pagina',f.pagina||1).set('tamano',f.tamano||12);if(f.q)p=p.set('q',f.q);if(f.estado)p=p.set('estado',f.estado);return this.http.get<PaginaPedidos>(`${this.base}/pedidos/`,{params:p});}
  opciones():Observable<OpcionesPedidos>{return this.http.get<OpcionesPedidos>(`${this.base}/pedidos/opciones/`);}
  detalle(id:number):Observable<PedidoVenta>{return this.http.get<PedidoVenta>(`${this.base}/pedidos/${id}/`);}
  crear(d:GuardarPedidoPayload):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/`,d);}
  crearYReservar(d:GuardarPedidoPayload):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/crear-y-reservar/`,d);}
  actualizar(id:number,d:GuardarPedidoPayload):Observable<PedidoVenta>{return this.http.patch<PedidoVenta>(`${this.base}/pedidos/${id}/`,d);}
  confirmar(id:number):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/${id}/confirmar/`,{});}
  cancelar(id:number,motivo:string):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/${id}/cancelar/`,{motivo});}
  asignar(id:number,ids:number[]):Observable<PedidoVenta>{return this.http.put<PedidoVenta>(`${this.base}/pedidos/${id}/preparadores/`,{usuario_ids:ids});}
  bandeja():Observable<PaginaPedidos>{return this.http.get<PaginaPedidos>(`${this.base}/preparacion/`);}
  escanear(id:number,codigo:string,clave:string):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/${id}/escanear/`,{codigo,clave_idempotencia:clave});}
  contar(id:number,productoId:number,presentacionId:number,cantidad:number,clave:string):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/${id}/contar/`,{producto_id:productoId,presentacion_id:presentacionId,cantidad,clave_idempotencia:clave});}
  tomarProducto(id:number,productoId:number):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/${id}/productos/tomar/`,{producto_id:productoId});}
  liberarProducto(id:number,productoId:number):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/${id}/productos/liberar/`,{producto_id:productoId});}
  revertir(id:number,eventoId:number,motivo:string,clave:string):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/${id}/eventos/${eventoId}/revertir/`,{motivo,clave_idempotencia:clave});}
  reportarFaltante(id:number,productoId:number,cantidad:number,descripcion:string):Observable<unknown>{return this.http.post(`${this.base}/pedidos/${id}/faltantes/`,{producto_id:productoId,cantidad_base_faltante:cantidad,descripcion});}
  resolverFaltante(incidenciaId:number,detalleId:number|null,nuevaCantidad:number|null,resolucion:string):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/incidencias/${incidenciaId}/resolver/`,{detalle_id:detalleId,nueva_cantidad_vigente:nuevaCantidad,resolucion});}
  finalizar(id:number):Observable<PedidoVenta>{return this.http.post<PedidoVenta>(`${this.base}/pedidos/${id}/finalizar/`,{});}
  listarVentas(f:{q?:string;condicion_pago?:string;estado_pago?:string;fecha_desde?:string;fecha_hasta?:string;pagina?:number;tamano?:number}={}):Observable<PaginaVentas>{let p=new HttpParams().set('pagina',f.pagina||1).set('tamano',f.tamano||12);if(f.q)p=p.set('q',f.q);if(f.condicion_pago)p=p.set('condicion_pago',f.condicion_pago);if(f.estado_pago)p=p.set('estado_pago',f.estado_pago);if(f.fecha_desde)p=p.set('fecha_desde',f.fecha_desde);if(f.fecha_hasta)p=p.set('fecha_hasta',f.fecha_hasta);return this.http.get<PaginaVentas>(`${this.base}/ventas/`,{params:p});}
  opcionesVentas():Observable<OpcionesVentas>{return this.http.get<OpcionesVentas>(`${this.base}/ventas/opciones/`);}
  venta(id:number):Observable<Venta>{return this.http.get<Venta>(`${this.base}/ventas/${id}/`);}
  confirmarVenta(d:ConfirmarVentaPayload):Observable<Venta>{return this.http.post<Venta>(`${this.base}/ventas/`,d);}
  convertirPedido(id:number,d:ConfirmarVentaPayload):Observable<Venta>{return this.http.post<Venta>(`${this.base}/pedidos/${id}/convertir-venta/`,d);}
  deuda(clienteId:number):Observable<DeudaCliente>{return this.http.get<DeudaCliente>(`${this.base}/clientes/${clienteId}/deuda/`);}
  pagos(clienteId?:number):Observable<{resultados:Pago[]}>{let p=new HttpParams();if(clienteId)p=p.set('cliente_id',clienteId);return this.http.get<{resultados:Pago[]}>(`${this.base}/pagos/`,{params:p});}
  registrarPago(d:RegistrarPagoPayload):Observable<Pago>{return this.http.post<Pago>(`${this.base}/pagos/`,d);}
  anularPago(id:number,motivo:string):Observable<Pago>{return this.http.post<Pago>(`${this.base}/pagos/${id}/anular/`,{motivo});}
  documentoVenta(id:number):Observable<Blob>{return this.http.get(`${this.base}/ventas/${id}/documento/`,{responseType:'blob'});}
  documentoPago(id:number):Observable<Blob>{return this.http.get(`${this.base}/pagos/${id}/documento/`,{responseType:'blob'});}
  enviarDocumento(tipo:'venta'|'pago',id:number,destinatario:string):Observable<{id_envio:number;estado:string;error:string}>{return this.http.post<{id_envio:number;estado:string;error:string}>(`${this.base}/documentos/${tipo}/${id}/enviar/`,{destinatario});}
  crearPlanPago(ventaId:number,d:CrearPlanPagoPayload):Observable<PlanPago>{return this.http.post<PlanPago>(`${this.base}/ventas/${ventaId}/plan-pago/`,d);}
  planPago(ventaId:number):Observable<PlanPago>{return this.http.get<PlanPago>(`${this.base}/ventas/${ventaId}/plan-pago/`);}
  consultarProducto(codigo:string):Observable<ConsultaProductoCodigo>{return this.http.get<ConsultaProductoCodigo>(`${this.base}/productos/consultar-codigo/`,{params:new HttpParams().set('codigo',codigo)});}
}
