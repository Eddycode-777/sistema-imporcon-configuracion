import { inject, Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { CasoInventario, CompraProductoInventario, ConciliacionInventario, DetalleInventario, PaginaCasos, PaginaExistencias, UbicacionInventario } from '../models/inventory.models';

@Injectable({providedIn:'root'})
export class InventoryService {
  private readonly http=inject(HttpClient);private readonly base=`${environment.apiUrl}/inventory`;
  listar(f:{q?:string;ubicacion_id?:number|null;apertura?:string;bajo_minimo?:boolean;con_ingresos_pendientes?:boolean;pagina?:number;tamano?:number}):Observable<PaginaExistencias>{let p=new HttpParams();if(f.q)p=p.set('q',f.q);if(f.ubicacion_id)p=p.set('ubicacion_id',f.ubicacion_id);if(f.apertura)p=p.set('apertura',f.apertura);if(f.bajo_minimo)p=p.set('bajo_minimo','true');if(f.con_ingresos_pendientes)p=p.set('con_ingresos_pendientes','true');p=p.set('pagina',f.pagina||1).set('tamano',f.tamano||12);return this.http.get<PaginaExistencias>(`${this.base}/productos/`,{params:p});}
  detalle(id:number):Observable<DetalleInventario>{return this.http.get<DetalleInventario>(`${this.base}/productos/${id}/`);}
  compras(id:number):Observable<{compras:CompraProductoInventario[]}>{return this.http.get<{compras:CompraProductoInventario[]}>(`${this.base}/productos/${id}/compras/`);}
  abrir(id:number,data:object):Observable<any>{return this.http.post(`${this.base}/productos/${id}/apertura/`,data);}
  configurar(id:number,data:object):Observable<DetalleInventario>{return this.http.put<DetalleInventario>(`${this.base}/productos/${id}/configuracion/`,data);}
  ubicaciones(inactivas=false):Observable<{ubicaciones:UbicacionInventario[]}>{return this.http.get<{ubicaciones:UbicacionInventario[]}>(`${this.base}/ubicaciones/`,{params:inactivas?new HttpParams().set('incluir_inactivas','true'):undefined});}
  crearUbicacion(data:object):Observable<UbicacionInventario>{return this.http.post<UbicacionInventario>(`${this.base}/ubicaciones/`,data);}
  actualizarUbicacion(id:number,data:object):Observable<UbicacionInventario>{return this.http.patch<UbicacionInventario>(`${this.base}/ubicaciones/${id}/`,data);}
  desactivarUbicacion(id:number):Observable<UbicacionInventario>{return this.http.delete<UbicacionInventario>(`${this.base}/ubicaciones/${id}/`);}
  listarCasos(f:{q?:string;producto_id?:number|null;motivo?:string;estado?:string;fecha_desde?:string;fecha_hasta?:string;pagina?:number}={}):Observable<PaginaCasos>{let p=new HttpParams().set('pagina',f.pagina||1);if(f.q)p=p.set('q',f.q);if(f.producto_id)p=p.set('producto_id',f.producto_id);if(f.motivo)p=p.set('motivo',f.motivo);if(f.estado)p=p.set('estado',f.estado);if(f.fecha_desde)p=p.set('fecha_desde',f.fecha_desde);if(f.fecha_hasta)p=p.set('fecha_hasta',f.fecha_hasta);return this.http.get<PaginaCasos>(`${this.base}/casos/`,{params:p});}
  detalleCaso(id:number):Observable<CasoInventario>{return this.http.get<CasoInventario>(`${this.base}/casos/${id}/`);}
  crearCaso(data:FormData):Observable<CasoInventario>{return this.http.post<CasoInventario>(`${this.base}/casos/`,data);}
  confirmarPerdida(id:number,data:FormData):Observable<any>{return this.http.post(`${this.base}/casos/${id}/confirmar/`,data);}
  cerrarCaso(id:number,explicacion:string):Observable<CasoInventario>{return this.http.post<CasoInventario>(`${this.base}/casos/${id}/cerrar/`,{explicacion});}
  reabrirCaso(id:number,explicacion:string):Observable<CasoInventario>{return this.http.post<CasoInventario>(`${this.base}/casos/${id}/reabrir/`,{explicacion});}
  recuperarCaso(id:number,data:FormData):Observable<any>{return this.http.post(`${this.base}/casos/${id}/recuperar/`,data);}
  corregirCaso(id:number,data:FormData):Observable<any>{return this.http.post(`${this.base}/casos/${id}/corregir/`,data);}
  anularCaso(id:number,explicacion:string,clave:string):Observable<any>{return this.http.post(`${this.base}/casos/${id}/anular/`,{explicacion,clave_idempotencia:clave});}
  corregirRegistro(data:object):Observable<any>{return this.http.post(`${this.base}/correcciones/`,data);}
  registrarAumento(idProducto:number,data:object):Observable<any>{return this.http.post(`${this.base}/productos/${idProducto}/aumentos/`,data);}
  conciliaciones(estado=''):Observable<{conciliaciones:ConciliacionInventario[]}>{return this.http.get<{conciliaciones:ConciliacionInventario[]}>(`${this.base}/conciliaciones/`,{params:estado?new HttpParams().set('estado',estado):undefined});}
  confirmarConciliacion(id:number,data:object):Observable<any>{return this.http.post(`${this.base}/conciliaciones/${id}/`,data);}
}
