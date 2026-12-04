import { inject, Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { CategoriaCatalogo, CodigoPresentacion, CrearProductoCatalogo, DetalleAbastecimientoCatalogo, GtinAutorizado, IdentificacionCatalogo, IdentificacionEscaneada, IngresoPendienteCatalogo, PedidoCatalogacion, ProductoCatalogo } from '../models/catalog.models';

@Injectable({ providedIn: 'root' })
export class CatalogService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiUrl}/catalog`;

  listarCategorias(incluirInactivas = false): Observable<{ categorias: CategoriaCatalogo[] }> {
    const params = incluirInactivas ? new HttpParams().set('incluir_inactivas', 'true') : undefined;
    return this.http.get<{ categorias: CategoriaCatalogo[] }>(`${this.base}/categorias/`, { params });
  }
  crearCategoria(data: object): Observable<CategoriaCatalogo> { return this.http.post<CategoriaCatalogo>(`${this.base}/categorias/`, data); }
  actualizarCategoria(id: number, data: object): Observable<CategoriaCatalogo> { return this.http.patch<CategoriaCatalogo>(`${this.base}/categorias/${id}/`, data); }
  desactivarCategoria(id: number): Observable<CategoriaCatalogo> { return this.http.delete<CategoriaCatalogo>(`${this.base}/categorias/${id}/`); }

  listarProductos(q?: string, categoriaId?: number | null, incluirInactivos = false): Observable<{ productos: ProductoCatalogo[] }> {
    let params = new HttpParams();
    if (q) params = params.set('q', q);
    if (categoriaId) params = params.set('categoria_id', categoriaId);
    if (incluirInactivos) params = params.set('incluir_inactivos', 'true');
    return this.http.get<{ productos: ProductoCatalogo[] }>(`${this.base}/productos/`, { params });
  }
  detalleProducto(id: number): Observable<ProductoCatalogo> { return this.http.get<ProductoCatalogo>(`${this.base}/productos/${id}/`); }
  crearProducto(data: CrearProductoCatalogo, fotoPrincipal?: File | null, galeria: File[] = []): Observable<ProductoCatalogo> {
    const cuerpo = new FormData();
    cuerpo.append('nombre', data.nombre);
    cuerpo.append('categoria_id', String(data.categoria_id));
    cuerpo.append('presentacion_base', data.presentacion_base);
    if (data.familia_predictiva_id) cuerpo.append('familia_predictiva_id', String(data.familia_predictiva_id));
    if (data.descripcion) cuerpo.append('descripcion', data.descripcion);
    const etiquetas = data.etiquetas || [];
    for (const etiqueta of etiquetas) cuerpo.append('etiquetas', etiqueta);
    if (fotoPrincipal) cuerpo.append('foto_principal_archivo', fotoPrincipal, fotoPrincipal.name);
    for (const foto of galeria) cuerpo.append('fotos_galeria_archivos', foto, foto.name);
    return this.http.post<ProductoCatalogo>(`${this.base}/productos/`, cuerpo);
  }
  actualizarProducto(id: number, data: any, fotoPrincipal?: File | null): Observable<ProductoCatalogo> {
    const cuerpo = new FormData();
    cuerpo.append('nombre', data.nombre);
    cuerpo.append('categoria_id', String(data.categoria_id));
    cuerpo.append('descripcion', data.descripcion || '');
    cuerpo.append('familia_predictiva_id', data.familia_predictiva_id ? String(data.familia_predictiva_id) : '');
    for (const etiqueta of data.etiquetas || []) cuerpo.append('etiquetas', etiqueta);
    if (fotoPrincipal) cuerpo.append('foto_principal_archivo', fotoPrincipal, fotoPrincipal.name);
    return this.http.patch<ProductoCatalogo>(`${this.base}/productos/${id}/`, cuerpo);
  }
  desactivarProducto(id: number): Observable<ProductoCatalogo> { return this.http.delete<ProductoCatalogo>(`${this.base}/productos/${id}/`); }

  agregarPresentacion(idProducto: number, data: object): Observable<ProductoCatalogo> { return this.http.post<ProductoCatalogo>(`${this.base}/productos/${idProducto}/presentaciones/`, data); }
  actualizarPresentacion(id: number, data: object): Observable<ProductoCatalogo> { return this.http.patch<ProductoCatalogo>(`${this.base}/presentaciones/${id}/`, data); }
  desactivarPresentacion(id: number): Observable<ProductoCatalogo> { return this.http.delete<ProductoCatalogo>(`${this.base}/presentaciones/${id}/`); }

  agregarFoto(idProducto: number, data: object): Observable<ProductoCatalogo> { return this.http.post<ProductoCatalogo>(`${this.base}/productos/${idProducto}/fotos/`, data); }
  marcarFotoPrincipal(idProducto: number, idFoto: number): Observable<ProductoCatalogo> { return this.http.patch<ProductoCatalogo>(`${this.base}/productos/${idProducto}/fotos/${idFoto}/`, {}); }
  eliminarFoto(idProducto: number, idFoto: number): Observable<ProductoCatalogo> { return this.http.delete<ProductoCatalogo>(`${this.base}/productos/${idProducto}/fotos/${idFoto}/`); }

  listarCodigos(q = '', simbologia = '', pendientes = false, incluirInactivos = false): Observable<{ identificaciones: IdentificacionCatalogo[] }> {
    let params = new HttpParams();
    if (q) params = params.set('q', q);
    if (simbologia) params = params.set('simbologia', simbologia);
    if (pendientes) params = params.set('pendientes', 'true');
    if (incluirInactivos) params = params.set('incluir_inactivos', 'true');
    return this.http.get<{ identificaciones: IdentificacionCatalogo[] }>(`${this.base}/codigos/`, { params });
  }
  escanear(valor: string): Observable<IdentificacionEscaneada> { return this.http.get<IdentificacionEscaneada>(`${this.base}/codigos/escanear/`, { params: new HttpParams().set('valor', valor) }); }
  listarGtins(estado = ''): Observable<{ gtins: GtinAutorizado[] }> {
    const params = estado ? new HttpParams().set('estado', estado) : undefined;
    return this.http.get<{ gtins: GtinAutorizado[] }>(`${this.base}/gtins/`, { params });
  }
  registrarGtins(valores: string[], referencia: string): Observable<{ gtins: GtinAutorizado[] }> { return this.http.post<{ gtins: GtinAutorizado[] }>(`${this.base}/gtins/`, { valores, referencia }); }
  asignarEan13(idPresentacion: number, gtinId: number): Observable<CodigoPresentacion> { return this.http.post<CodigoPresentacion>(`${this.base}/presentaciones/${idPresentacion}/codigo/ean13/`, { gtin_id: gtinId }); }
  generarCode128(idPresentacion: number): Observable<CodigoPresentacion> { return this.http.post<CodigoPresentacion>(`${this.base}/presentaciones/${idPresentacion}/codigo/code128/`, {}); }
  corregirCodigo(idCodigo: number, data: object): Observable<CodigoPresentacion> { return this.http.post<CodigoPresentacion>(`${this.base}/codigos/${idCodigo}/corregir/`, data); }
  vistaPreviaSvg(idCodigo: number): Observable<Blob> { return this.http.get(`${this.base}/codigos/${idCodigo}/svg/`, { responseType: 'blob' }); }
  emitirEtiquetas(data: object): Observable<Blob> { return this.http.post(`${this.base}/etiquetas/emitir/`, data, { responseType: 'blob' }); }
  listarPedidosCatalogacion(q='',marca=''): Observable<{pedidos:PedidoCatalogacion[]}> {let params=new HttpParams();if(q)params=params.set('q',q);if(marca)params=params.set('marca',marca);return this.http.get<{pedidos:PedidoCatalogacion[]}>(`${this.base}/desde-pedido/pedidos/`,{params});}
  listarIngresosPendientes(productoId?:number):Observable<{ingresos:IngresoPendienteCatalogo[]}>{const params=productoId?new HttpParams().set('producto_id',productoId):undefined;return this.http.get<{ingresos:IngresoPendienteCatalogo[]}>(`${this.base}/desde-pedido/ingresos-pendientes/`,{params});}
  detallePedidoCatalogacion(id:number,marca=''):Observable<{id_pedido:number;numero_pedido:string;detalles:DetalleAbastecimientoCatalogo[]}>{return this.http.get<any>(`${this.base}/desde-pedido/pedidos/${id}/`,{params:marca?new HttpParams().set('marca',marca):undefined});}
  detalleLineaCatalogacion(id:number):Observable<DetalleAbastecimientoCatalogo>{return this.http.get<DetalleAbastecimientoCatalogo>(`${this.base}/desde-pedido/lineas/${id}/`);}
  iniciarCatalogacion(id:number,requiere_desglose:boolean):Observable<any>{return this.http.post(`${this.base}/desde-pedido/lineas/${id}/`,{requiere_desglose});}
  agregarVinculo(id:number,data:object):Observable<any>{return this.http.post(`${this.base}/desde-pedido/lineas/${id}/vinculos/`,data);}
  actualizarVinculo(id:number,data:object):Observable<any>{return this.http.patch(`${this.base}/desde-pedido/vinculos/${id}/`,data);}
  retirarVinculo(id:number,motivo:string):Observable<any>{return this.http.delete(`${this.base}/desde-pedido/vinculos/${id}/`,{body:{motivo}});}
  confirmarCatalogacion(id:number,data:object):Observable<any>{return this.http.post(`${this.base}/desde-pedido/lineas/${id}/confirmar/`,data);}
  distribuirIncidencia(vinculo:number,data:object):Observable<any>{return this.http.post(`${this.base}/desde-pedido/vinculos/${vinculo}/distribuciones/`,data);}
  revisarIngreso(vinculo:number,justificacion=''):Observable<any>{return this.http.get(`${this.base}/desde-pedido/vinculos/${vinculo}/ingreso/`,{params:justificacion?new HttpParams().set('justificacion',justificacion):undefined});}
  confirmarIngreso(vinculo:number,data:object):Observable<any>{return this.http.post(`${this.base}/desde-pedido/vinculos/${vinculo}/ingreso/`,data);}
  marcasPedido(id:number):Observable<{marcas:Record<number,string>}>{return this.http.get<{marcas:Record<number,string>}>(`${this.base}/desde-pedido/pedidos/${id}/marcas/`);}
  inventarioProducto(id:number):Observable<any>{return this.http.get(`${environment.apiUrl}/inventory/productos/${id}/`);}
}
