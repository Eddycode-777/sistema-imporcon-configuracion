import { inject, Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { AgenteCompra, ConfirmacionCotizacion, FormularioCotizacion, ItemCotizacion, LineaPedido, Pedido, PedidoDetalle, Proveedor, RegistroCotizacionManual, ResultadoCierreSolicitud, SolicitudCotizacion } from '../models/supply.models';

@Injectable({ providedIn: 'root' })
export class SupplyService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiUrl}/supply`;
  listarPedidos(estado?: string): Observable<{ pedidos: Pedido[] }> { const params = estado ? new HttpParams().set('estado', estado) : undefined; return this.http.get<{ pedidos: Pedido[] }>(`${this.base}/pedidos/`, { params }); }
  crearPedido(data: object): Observable<Pedido> { return this.http.post<Pedido>(`${this.base}/pedidos/`, data); }
  detallePedido(id: number): Observable<PedidoDetalle> { return this.http.get<PedidoDetalle>(`${this.base}/pedidos/${id}/`); }
  actualizarPedido(id: number, data: object): Observable<Pedido> { return this.http.patch<Pedido>(`${this.base}/pedidos/${id}/editar/`, data); }
  cancelarPedido(id: number, motivo?: string): Observable<Pedido> { return this.http.post<Pedido>(`${this.base}/pedidos/${id}/cancelar/`, { motivo }); }
  historialPedido(id: number): Observable<{ historial: Array<{ descripcion_cambio: string; origen_cambio: string; usuario_id: number; fecha_cambio: string }> }> { return this.http.get<{ historial: Array<{ descripcion_cambio: string; origen_cambio: string; usuario_id: number; fecha_cambio: string }> }>(`${this.base}/pedidos/${id}/historial/`); }
  documentosPedido(id: number): Observable<{ documentos: Array<{ archivo_url: string; fecha_generacion: string }> }> { return this.http.get<{ documentos: Array<{ archivo_url: string; fecha_generacion: string }> }>(`${this.base}/pedidos/${id}/documentos/`); }
  exportarPlanificacionPdf(id: number): Observable<Blob> { return this.http.get(`${this.base}/pedidos/${id}/planificacion/pdf/`, { responseType: 'blob' }); }
  exportarPlanificacionExcel(id: number): Observable<Blob> { return this.http.get(`${this.base}/pedidos/${id}/planificacion/excel/`, { responseType: 'blob' }); }
  exportarResumenVigentePdf(id:number):Observable<Blob>{return this.http.get(`${this.base}/pedidos/${id}/resumen-vigente/pdf/`,{responseType:'blob'});}
  agregarLinea(idPedido: number, data: Record<string, unknown>, foto?: File | null): Observable<LineaPedido> { return this.http.post<LineaPedido>(`${this.base}/pedidos/${idPedido}/lineas/`, this.lineaFormData(data, foto)); }
  actualizarLinea(id: number, data: Record<string, unknown>, foto?: File | null): Observable<LineaPedido> { return this.http.patch<LineaPedido>(`${this.base}/lineas/${id}/`, this.lineaFormData(data, foto)); }
  eliminarLinea(id: number): Observable<void> { return this.http.delete<void>(`${this.base}/lineas/${id}/`); }
  cambiarEstadoPlanificacion(id: number, estado_planificacion: string): Observable<unknown> { return this.http.patch(`${this.base}/lineas/${id}/estado-planificacion/`, { estado_planificacion }); }
  registrarReferencia(id: number, data: object): Observable<unknown> { return this.http.post(`${this.base}/lineas/${id}/consulta-referencia/`, data); }
  pasarGestion(id: number, precios: object[]): Observable<unknown> { return this.http.post(`${this.base}/pedidos/${id}/pasar-a-gestion/`, { precios }); }
  listarAgentes(): Observable<{ agentes: AgenteCompra[] }> { return this.http.get<{ agentes: AgenteCompra[] }>(`${this.base}/agentes-compra/`); }
  crearAgente(data: object): Observable<AgenteCompra> { return this.http.post<AgenteCompra>(`${this.base}/agentes-compra/crear/`, data); }
  listarProveedores(): Observable<{ proveedores: Proveedor[] }> { return this.http.get<{ proveedores: Proveedor[] }>(`${this.base}/proveedores/`); }
  crearProveedor(data: object): Observable<Proveedor> { return this.http.post<Proveedor>(`${this.base}/proveedores/`, data); }
  listarSolicitudes(idPedido: number): Observable<{ solicitudes: SolicitudCotizacion[] }> { return this.http.get<{ solicitudes: SolicitudCotizacion[] }>(`${this.base}/solicitudes/`, { params: { id_pedido: idPedido } }); }
  crearSolicitud(idPedido: number): Observable<SolicitudCotizacion> { return this.http.post<SolicitudCotizacion>(`${this.base}/solicitudes/`, { id_pedido: idPedido }); }
  detalleSolicitud(id: number): Observable<SolicitudCotizacion> { return this.http.get<SolicitudCotizacion>(`${this.base}/solicitudes/${id}/`); }
  eliminarSolicitud(id:number):Observable<void>{return this.http.delete<void>(`${this.base}/solicitudes/${id}/`);}
  agregarItem(idSolicitud: number, data: object): Observable<ItemCotizacion> { return this.http.post<ItemCotizacion>(`${this.base}/solicitudes/${idSolicitud}/items/`, data); }
  eliminarItemCotizacion(id:number):Observable<void>{return this.http.delete<void>(`${this.base}/items/${id}/`);}
  enviarSolicitud(id: number): Observable<{ id_envio:number; token_formulario: string; url_formulario: string; fecha_expiracion?:string }> { return this.http.post<{ id_envio:number; token_formulario: string; url_formulario: string; fecha_expiracion?:string }>(`${this.base}/solicitudes/${id}/enviar/`, { metodo: 'link_manual' }); }
  descargarAccesoCotizacionPdf(token:string):Observable<Blob>{return this.http.get(`${this.base}/solicitudes/acceso/${encodeURIComponent(token)}/pdf/`,{responseType:'blob'});}
  cerrarSolicitud(id: number): Observable<ResultadoCierreSolicitud> { return this.http.post<ResultadoCierreSolicitud>(`${this.base}/solicitudes/${id}/cerrar/`, {}); }
  marcarConfirmacionEnviada(id:number):Observable<ConfirmacionCotizacion>{return this.http.post<ConfirmacionCotizacion>(`${this.base}/confirmaciones/${id}/marcar-enviada/`,{});}
  nuevaVersionConfirmacion(id:number,nota_version:string):Observable<ConfirmacionCotizacion>{return this.http.post<ConfirmacionCotizacion>(`${this.base}/confirmaciones/${id}/nueva-version/`,{nota_version});}
  abrirConfirmacion(token:string):Observable<ConfirmacionCotizacion>{return this.http.get<ConfirmacionCotizacion>(`${this.base}/publico/confirmacion/${token}/`);}
  responderManual(respuestas: object[]): Observable<unknown> { return this.http.post(`${this.base}/respuestas-manuales/`, { respuestas }); }
  registrarCotizacionManual(idPedido:number,data:Omit<RegistroCotizacionManual,'origen_producto'>):Observable<ResultadoCierreSolicitud>{return this.http.post<ResultadoCierreSolicitud>(`${this.base}/pedidos/${idPedido}/cotizacion-manual/`,data);}
  decidirItem(id: number, aprobar: boolean, motivo_rechazo?: string, datos?:object): Observable<ItemCotizacion> { return this.http.post<ItemCotizacion>(`${this.base}/items/${id}/decidir/`, { aprobar, motivo_rechazo, ...datos }); }
  registrarComoCompraSeparada(id:number):Observable<ItemCotizacion>{return this.http.post<ItemCotizacion>(`${this.base}/items/${id}/compra-separada/`,{});}
  actualizarAprobacion(id:number,datos:object):Observable<ItemCotizacion>{return this.http.put<ItemCotizacion>(`${this.base}/items/${id}/decidir/`,datos);}
  recotizarItem(id: number): Observable<ItemCotizacion> { return this.http.post<ItemCotizacion>(`${this.base}/items/${id}/recotizar/`, {}); }
  abrirFormulario(token: string): Observable<FormularioCotizacion> { return this.http.get<FormularioCotizacion>(`${this.base}/publico/formulario/${token}/`); }
  responderFormulario(token:string,respuestas:object[],fotos:Record<number,File|null>):Observable<unknown>{const form=new FormData();form.append('respuestas',JSON.stringify(respuestas));for(const [id,archivo] of Object.entries(fotos))if(archivo)form.append(`foto_${id}`,archivo,archivo.name);return this.http.post(`${this.base}/publico/formulario/${token}/responder/`,form);}
  analizarExcel(id: number, archivo: File): Observable<any> { const f=new FormData(); f.append('archivo',archivo); return this.http.post(`${this.base}/pedidos/${id}/importacion-excel/analizar/`,f); }
  prepararExcel(id: number, archivo: File, decisiones: object, encabezado: object): Observable<any> { const f=new FormData(); f.append('archivo',archivo); f.append('decisiones',JSON.stringify(decisiones)); f.append('encabezado',JSON.stringify(encabezado)); return this.http.post(`${this.base}/pedidos/${id}/importacion-excel/preparar/`,f); }
  conciliarExcel(sesion: string, decisiones: object[]): Observable<any> { return this.http.patch(`${this.base}/importacion-excel/${sesion}/`,{decisiones}); }
  confirmarExcel(sesion: string): Observable<any> { return this.http.post(`${this.base}/importacion-excel/${sesion}/confirmar/`,{}); }
  recepcionPorPedido(idPedido:number):Observable<any>{return this.http.get(`${this.base}/pedidos/${idPedido}/recepcion/`);}
  guardarConteo(id:number,cajas:number,motivo?:string):Observable<any>{return this.http.patch(`${this.base}/recepciones/${id}/conteo/`,{cajas_contadas:cajas,motivo});}
  crearIncidencia(id:number,data:Record<string,any>,foto?:File|null):Observable<any>{return this.http.post(`${this.base}/recepciones/${id}/incidencias/`,this.formData(data,foto));}
  actualizarIncidencia(id:number,idIncidencia:number,data:Record<string,any>,foto?:File|null):Observable<any>{return this.http.patch(`${this.base}/recepciones/${id}/incidencias/${idIncidencia}/`,this.formData(data,foto));}
  rectificarIncidencia(id:number,idIncidencia:number,data:Record<string,any>):Observable<any>{return this.http.patch(`${this.base}/recepciones/${id}/incidencias/${idIncidencia}/rectificar/`,data);}
  anularIncidencia(id:number,idIncidencia:number,motivo:string):Observable<any>{return this.http.post(`${this.base}/recepciones/${id}/incidencias/${idIncidencia}/anular/`,{motivo});}
  finalizarRecepcion(id:number):Observable<any>{return this.http.post(`${this.base}/recepciones/${id}/finalizar/`,{});}
  private formData(data:Record<string,any>,foto?:File|null):FormData{const f=new FormData();for(const [k,v] of Object.entries(data))if(v!==undefined&&v!==null)f.append(k,String(v));if(foto)f.append('foto_evidencia',foto);return f;}
  private lineaFormData(data:Record<string,unknown>,foto?:File|null):FormData{const f=new FormData();for(const [k,v] of Object.entries(data))if(v!==undefined&&v!==null)f.append(k,String(v));if(foto)f.append('foto_planificacion',foto);return f;}
}
