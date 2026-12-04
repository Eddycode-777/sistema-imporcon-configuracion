import { CommonModule } from '@angular/common';
import { Component, computed, HostListener, inject, OnDestroy, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { finalize, forkJoin, map, of, switchMap } from 'rxjs';
import { QRCodeComponent } from 'angularx-qrcode';
import { ProductoCatalogo } from '../../../../../core/models/catalog.models';
import { AgenteCompra, ConfirmacionCotizacion, DatosAprobacionCotizacion, EstadoPlanificacionLinea, ItemCotizacion, LineaPedido, PedidoDetalle, Proveedor, RegistroCotizacionManual, SolicitudCotizacion, TipoCotizacion } from '../../../../../core/models/supply.models';
import { ExistenciaProducto } from '../../../../../core/models/inventory.models';
import { CatalogService } from '../../../../../core/services/catalog.service';
import { InventoryService } from '../../../../../core/services/inventory.service';
import { SupplyService } from '../../../../../core/services/supply.service';
import { ActionDialogComponent, ActionDialogType } from '../../../../../shared/components/action-dialog/action-dialog.component';

interface SupplyDialogState {
  title: string;
  message: string;
  type: ActionDialogType;
  confirmText: string;
  inputLabel?: string;
  inputType?: 'text' | 'number';
  inputPlaceholder?: string;
  inputRequired?: boolean;
}

interface ItemCotizacionPendiente {
  id_linea: number;
  tipo: TipoCotizacion;
  cantidad_adicional?: string;
  descripcion: string;
}

@Component({ selector: 'app-pedido-detail', standalone: true, imports: [CommonModule, FormsModule, RouterLink, QRCodeComponent, ActionDialogComponent], templateUrl: './pedido-detail.component.html', styleUrls: ['./pedido-detail.component.scss', './pedido-detail.component.overrides.scss', './pedido-detail.cotizaciones.scss', './pedido-detail.excel-results.scss'] })
export class PedidoDetailComponent implements OnInit, OnDestroy {
  private readonly api = inject(SupplyService); private readonly inventoryApi = inject(InventoryService); private readonly catalogApi = inject(CatalogService); private readonly route = inject(ActivatedRoute); private readonly router = inject(Router);
  readonly id = Number(this.route.snapshot.paramMap.get('id'));
  readonly detalle = signal<PedidoDetalle | null>(null); readonly proveedores = signal<Proveedor[]>([]); readonly agentes = signal<AgenteCompra[]>([]); readonly solicitudes = signal<SolicitudCotizacion[]>([]);
  readonly recepcion = signal<any | null>(null);
  readonly historial = signal<Array<{descripcion_cambio:string;origen_cambio:string;usuario_id:number;fecha_cambio:string}>>([]); readonly documentos = signal<Array<{archivo_url:string;fecha_generacion:string}>>([]);
  readonly cargando = signal(true); readonly procesando = signal(false); readonly error = signal(''); readonly exito = signal('');
  readonly dialogo = signal<SupplyDialogState | null>(null);
  private accionDialogo: ((valor: string) => void) | null = null;
  readonly enlaceGenerado = signal<{ url: string; expiracion?: string; tipo: 'cotizacion' | 'confirmacion'; token?:string } | null>(null);
  readonly enlaceCopiado=signal(false);
  readonly panel = signal<'linea' | 'editar' | 'gestion' | 'cotizacion' | 'cotizacionManual' | 'aprobacion' | null>(null);
  readonly itemAprobacion = signal<ItemCotizacion | null>(null);
  readonly respuestaConsultada=signal<ItemCotizacion|null>(null);
  readonly editandoAprobacion = signal(false);
  readonly vistaCotizaciones=signal<'activas'|'historial'>('activas');
  readonly filtroCotizaciones=signal<'todas'|'borrador'|'esperando'|'por_decidir'|'resuelta'>('todas');
  readonly cotizacionAbierta=signal<number|null>(null);
  readonly itemsCotizacionPendientes=signal<ItemCotizacionPendiente[]>([]);
  readonly paginaCotizaciones=signal(1);
  readonly tamanoPaginaCotizaciones=10;
  readonly lineaEditada = signal<LineaPedido | null>(null);
  readonly lineaDetalle = signal<LineaPedido | null>(null);
  readonly detalleExcelSeleccionado = signal<LineaPedido | null>(null);
  readonly mostrarListaFormal = signal(false);
  readonly estadoExcel = signal<'todos' | 'embarcada' | 'en_bodega' | 'no_entregada'>('todos');
  readonly paginaExcel = signal(1); readonly tamanoPaginaExcel = 10;
  readonly paginaPlanificacion = signal(1); readonly tamanoPaginaPlanificacion = 10;
  readonly menuEstadoLinea = signal<number | null>(null);
  readonly menuExportacion = signal(false);
  readonly busquedaPlanificacion = signal('');
  readonly filtroEstadoPlanificacion = signal<'todos' | EstadoPlanificacionLinea>('todos');
  readonly productosInventario = signal<ExistenciaProducto[]>([]);
  readonly productosCatalogoInventario = signal<Record<number, ProductoCatalogo>>({});
  readonly productoInventarioSeleccionado = signal<ExistenciaProducto | null>(null);
  readonly productoCatalogoConsultado = signal<ProductoCatalogo | null>(null);
  readonly productoInventarioConsultado = signal<ExistenciaProducto | null>(null);
  readonly modoAgregarProducto = signal<'existente' | 'nuevo'>('existente');
  readonly cargandoInventario = signal(false);
  readonly cargandoDetalleProducto = signal(false);
  readonly busquedaInventario = signal('');
  readonly paginaInventario = signal(1);
  readonly totalInventario = signal(0);
  readonly totalPaginasInventario = signal(1);
  readonly tamanoPaginaInventario = 10;
  nuevaFoto: File | null = null; fotoEdicion: File | null = null;
  readonly paginaArmadoConfirmado = signal(1); readonly paginaAgregadasConfirmado = signal(1); readonly tamanoPaginaConfirmado = 10;
  readonly paginaArmadoGestion = signal(1); readonly paginaAgregadasGestion = signal(1); readonly tamanoPaginaGestion = 10;
  nuevaLinea = { descripcion_nueva: '', producto_id: null as number | null, cantidad: '0', unidad_texto: 'unidades', proveedor_id: null as number | null, proveedor_texto: '', indicaciones_compra: '', precio_unitario_rmb: '' };
  edicionLinea = { descripcion_nueva: '', cantidad: '0', unidad_texto: 'unidades', proveedor_id: null as number | null, proveedor_texto: '', indicaciones_compra: '', precio_unitario_rmb: '', eliminar_foto_planificacion: false };
  cotizacion = { solicitud_id: 0, id_linea: 0, tipo: 'nuevo_producto' as TipoCotizacion, cantidad_adicional: '' };
  aprobacion:DatosAprobacionCotizacion={cantidad_final:'',unidad:'unidades',precio_unitario_rmb:'',proveedor_id:null,proveedor_texto:'',observacion:''};
  registroManual:RegistroCotizacionManual={tipo:'aumento_cantidad',origen_producto:'existente',id_linea:null,descripcion_nueva:'',cantidad:'',unidad:'unidades',precio_unitario_rmb:'',proveedor_id:null,proveedor_texto:'',observacion:''};
  readonly pedido = computed(() => this.detalle()?.pedido); readonly activo = computed(() => !['confirmado','cancelado'].includes(this.pedido()?.estado ?? ''));
  readonly diasParaLlegada = computed<number | null>(() => {
    const fecha = this.recepcion()?.contenedor?.fecha_estimada_llegada;
    if (!fecha) return null;
    const [anio, mes, dia] = String(fecha).slice(0, 10).split('-').map(Number);
    const hoy = new Date();
    return Math.ceil((Date.UTC(anio, mes - 1, dia) - Date.UTC(hoy.getFullYear(), hoy.getMonth(), hoy.getDate())) / 86400000);
  });
  readonly urlRastreoContenedor = 'https://www.msc.com/en/track-a-shipment';
  readonly filasExcelVisibles = computed(() => this.estadoExcel()==='todos' ? this.detallesExcel() : this.detallesExcel().filter(l=>l.estado_cumplimiento===this.estadoExcel()));
  readonly totalPaginasExcel = computed(() => Math.max(1, Math.ceil(this.filasExcelVisibles().length / this.tamanoPaginaExcel)));
  readonly paginaFilasExcel = computed(() => { const inicio=(this.paginaExcel()-1)*this.tamanoPaginaExcel; return this.filasExcelVisibles().slice(inicio,inicio+this.tamanoPaginaExcel); });
  readonly lineasPlanificacion = computed(() => { const texto=this.busquedaPlanificacion().trim().toLocaleLowerCase(); const estado=this.filtroEstadoPlanificacion(); return this.activas(this.detalle()?.lineas).filter(l=>{const coincideEstado=estado==='todos'||l.estado_planificacion===estado;const contenido=[l.descripcion,l.proveedor_texto,this.nombreProveedor(l.proveedor_id),l.indicaciones_compra].filter(Boolean).join(' ').toLocaleLowerCase();return coincideEstado&&(!texto||contenido.includes(texto));}); });
  readonly totalPaginasPlanificacion = computed(() => Math.max(1, Math.ceil(this.lineasPlanificacion().length / this.tamanoPaginaPlanificacion)));
  readonly lineasPlanificacionPagina = computed(() => { const inicio=(this.paginaPlanificacion()-1)*this.tamanoPaginaPlanificacion; return this.lineasPlanificacion().slice(inicio,inicio+this.tamanoPaginaPlanificacion); });
  readonly lineasNoPreparadasGestion = computed(() => this.activas(this.detalle()?.lineas).filter(l => l.estado_planificacion !== 'listo' || !l.precio_unitario_rmb || Number(l.precio_unitario_rmb) <= 0));
  readonly armadoConfirmado = computed(() => this.detalle()?.armado_original ?? []);
  readonly agregadasConfirmadas = computed(() => (this.detalle()?.agregadas_post_gestion ?? []).filter(l=>l.estado_incorporacion==='aprobada'));
  readonly totalPaginasArmadoConfirmado = computed(() => Math.max(1, Math.ceil(this.armadoConfirmado().length / this.tamanoPaginaConfirmado)));
  readonly totalPaginasAgregadasConfirmado = computed(() => Math.max(1, Math.ceil(this.agregadasConfirmadas().length / this.tamanoPaginaConfirmado)));
  readonly armadoConfirmadoPagina = computed(() => { const inicio=(this.paginaArmadoConfirmado()-1)*this.tamanoPaginaConfirmado; return this.armadoConfirmado().slice(inicio,inicio+this.tamanoPaginaConfirmado); });
  readonly agregadasConfirmadasPagina = computed(() => { const inicio=(this.paginaAgregadasConfirmado()-1)*this.tamanoPaginaConfirmado; return this.agregadasConfirmadas().slice(inicio,inicio+this.tamanoPaginaConfirmado); });
  readonly armadoGestion = computed(() => this.detalle()?.armado_original ?? []);
  readonly agregadasGestion = computed(() => this.detalle()?.agregadas_post_gestion ?? []);
  readonly totalPaginasArmadoGestion = computed(() => Math.max(1, Math.ceil(this.armadoGestion().length / this.tamanoPaginaGestion)));
  readonly totalPaginasAgregadasGestion = computed(() => Math.max(1, Math.ceil(this.agregadasGestion().length / this.tamanoPaginaGestion)));
  readonly armadoGestionPagina = computed(() => { const inicio=(this.paginaArmadoGestion()-1)*this.tamanoPaginaGestion; return this.armadoGestion().slice(inicio,inicio+this.tamanoPaginaGestion); });
  readonly agregadasGestionPagina = computed(() => { const inicio=(this.paginaAgregadasGestion()-1)*this.tamanoPaginaGestion; return this.agregadasGestion().slice(inicio,inicio+this.tamanoPaginaGestion); });
  readonly cotizacionesActivas=computed(()=>this.solicitudes().filter(s=>s.estado!=='cerrada'));
  readonly cotizacionesHistorial=computed(()=>this.solicitudes().filter(s=>s.estado==='cerrada'));
  readonly cotizacionesFiltradas=computed(()=>{if(this.vistaCotizaciones()==='historial')return this.cotizacionesHistorial();const filtro=this.filtroCotizaciones();return this.cotizacionesActivas().filter(s=>filtro==='todas'||this.clasificacionCotizacion(s)===filtro);});
  readonly totalPaginasCotizaciones=computed(()=>Math.max(1,Math.ceil(this.cotizacionesFiltradas().length/this.tamanoPaginaCotizaciones)));
  readonly cotizacionesVisibles=computed(()=>{const inicio=(this.paginaCotizaciones()-1)*this.tamanoPaginaCotizaciones;return this.cotizacionesFiltradas().slice(inicio,inicio+this.tamanoPaginaCotizaciones);});
  readonly cotizacionesEsperando=computed(()=>this.cotizacionesActivas().filter(s=>this.clasificacionCotizacion(s)==='esperando').length);
  readonly cotizacionesPorDecidir=computed(()=>this.cotizacionesActivas().filter(s=>this.clasificacionCotizacion(s)==='por_decidir').length);
  readonly lineasParaAumentoManual=computed(()=>this.activas(this.detalle()?.lineas).filter(l=>l.estado_incorporacion==='aprobada'));
  private temporizadorCotizacion:ReturnType<typeof setInterval>|null=null;
  private actualizandoCotizacion=false;
  ngOnInit(): void { this.cargar();this.temporizadorCotizacion=setInterval(()=>this.actualizarCotizacionAbierta(),4000); }
  ngOnDestroy():void{if(this.temporizadorCotizacion)clearInterval(this.temporizadorCotizacion);}
  @HostListener('document:keydown.escape')
  cerrarConsultas():void{this.detalleExcelSeleccionado.set(null);this.mostrarListaFormal.set(false);this.menuExportacion.set(false);this.lineaDetalle.set(null);}
  @HostListener('document:click', ['$event'])
  cerrarMenuExportacion(evento: MouseEvent):void{
    const objetivo=evento.target;
    if(this.menuExportacion()&&objetivo instanceof Element&&!objetivo.closest('.export-menu'))this.menuExportacion.set(false);
  }
  abrirImportacion(): void { if (this.pedido()?.estado === 'en_gestion_con_agente') this.router.navigate(['/dashboard/importaciones/pedidos', this.id, 'importar-excel']); }
  cargar(): void { this.cargando.set(true); forkJoin({ detalle: this.api.detallePedido(this.id), proveedores: this.api.listarProveedores(), agentes: this.api.listarAgentes(), solicitudes: this.api.listarSolicitudes(this.id), historial:this.api.historialPedido(this.id), documentos:this.api.documentosPedido(this.id) }).pipe(finalize(() => this.cargando.set(false))).subscribe({ next: r => { this.detalle.set(r.detalle); this.proveedores.set(r.proveedores.proveedores); this.agentes.set(r.agentes.agentes); this.solicitudes.set(r.solicitudes.solicitudes);this.historial.set(r.historial.historial);this.documentos.set(r.documentos.documentos);if(r.detalle.pedido.estado==='confirmado'){this.api.recepcionPorPedido(this.id).subscribe({next:recepcion=>this.recepcion.set(recepcion),error:()=>this.recepcion.set(null)});}else this.recepcion.set(null); }, error: e => this.fallo(e) }); }
  abrirPanel(p: 'linea'|'gestion'|'cotizacion'): void { const abrir=this.panel()!==p;if(p==='linea'&&abrir)this.prepararLineaNueva();this.panel.set(abrir?p:null); this.limpiar(); }
  abrirAgregarProducto():void{
    if(!this.activo())return;
    this.prepararLineaNueva();
    if(this.esPlanificacion(this.pedido()?.estado??'')){
      this.modoAgregarProducto.set('existente');
      this.busquedaInventario.set('');
      this.paginaInventario.set(1);
      this.cargarProductosInventario();
    }else this.modoAgregarProducto.set('nuevo');
    this.panel.set('linea');
    this.limpiar();
  }
  cambiarModoAgregar(modo:'existente'|'nuevo'):void{
    if(this.modoAgregarProducto()===modo)return;
    this.modoAgregarProducto.set(modo);
    this.prepararLineaNueva();
    if(modo==='existente'){
      this.busquedaInventario.set('');
      this.paginaInventario.set(1);
      this.cargarProductosInventario();
    }
  }
  agregarLinea(): void { const datos=this.datosLinea(this.nuevaLinea); this.accion(this.api.agregarLinea(this.id,datos,this.nuevaFoto), 'Producto agregado.', () => { this.nuevaLinea={descripcion_nueva:'',producto_id:null,cantidad:'0',unidad_texto:'unidades',proveedor_id:null,proveedor_texto:'',indicaciones_compra:'',precio_unitario_rmb:''}; this.productoInventarioSeleccionado.set(null);this.nuevaFoto=null; this.panel.set(null); this.cargar(); }); }
  cargarProductosInventario():void{
    this.cargandoInventario.set(true);
    const q=this.busquedaInventario();
    forkJoin({inventario:this.inventoryApi.listar({q,pagina:this.paginaInventario(),tamano:this.tamanoPaginaInventario}),catalogo:this.catalogApi.listarProductos(q)}).pipe(finalize(()=>this.cargandoInventario.set(false))).subscribe({
      next:r=>{
        this.productosInventario.set(r.inventario.resultados.filter(p=>p.activo));
        this.productosCatalogoInventario.set(Object.fromEntries(r.catalogo.productos.map(p=>[p.id_producto,p])));
        this.totalInventario.set(r.inventario.total);
        this.totalPaginasInventario.set(Math.max(1,r.inventario.total_paginas));
      },
      error:e=>this.fallo(e)
    });
  }
  buscarProductoInventario(valor:string):void{this.busquedaInventario.set(valor);this.paginaInventario.set(1);this.cargarProductosInventario();}
  irPaginaInventario(pagina:number):void{if(pagina<1||pagina>this.totalPaginasInventario())return;this.paginaInventario.set(pagina);this.cargarProductosInventario();}
  hastaProductoInventario():number{return Math.min(this.paginaInventario()*this.tamanoPaginaInventario,this.totalInventario());}
  seleccionarProductoInventario(producto:ExistenciaProducto):void{this.productoInventarioSeleccionado.set(producto);this.nuevaFoto=null;this.nuevaLinea={descripcion_nueva:producto.nombre,producto_id:producto.producto_id,cantidad:'0',unidad_texto:'unidades',proveedor_id:producto.proveedor_referencia_id??null,proveedor_texto:producto.proveedor_referencia_id?'':producto.proveedor_referencia_nombre,indicaciones_compra:'',precio_unitario_rmb:''};this.cerrarDetalleProducto();this.limpiar();}
  cambiarProveedorNuevaLinea(proveedorId:number|null):void{this.nuevaLinea.proveedor_id=proveedorId;if(proveedorId)this.nuevaLinea.proveedor_texto='';}
  cambiarProductoSeleccionado():void{this.prepararLineaNueva();}
  catalogoProducto(productoId:number):ProductoCatalogo|null{return this.productosCatalogoInventario()[productoId]??null;}
  verDetalleProductoInventario(producto:ExistenciaProducto):void{
    this.productoInventarioConsultado.set(producto);
    this.productoCatalogoConsultado.set(this.catalogoProducto(producto.producto_id));
    this.cargandoDetalleProducto.set(true);
    this.catalogApi.detalleProducto(producto.producto_id).pipe(finalize(()=>this.cargandoDetalleProducto.set(false))).subscribe({next:detalle=>this.productoCatalogoConsultado.set(detalle),error:e=>this.fallo(e)});
  }
  cerrarDetalleProducto():void{this.productoCatalogoConsultado.set(null);this.productoInventarioConsultado.set(null);this.cargandoDetalleProducto.set(false);}
  ubicacionesProducto(producto:ExistenciaProducto|null):string{return producto?.ubicaciones?.map(u=>u.referencia||u.nombre).join(' · ')||'Sin ubicación asignada';}
  verDetalles(linea:LineaPedido):void{this.menuEstadoLinea.set(null);this.lineaDetalle.set(linea);}
  abrirEdicion(linea: LineaPedido):void{this.lineaEditada.set(linea);this.fotoEdicion=null;this.edicionLinea={descripcion_nueva:linea.descripcion,cantidad:linea.cantidad,unidad_texto:linea.unidad_texto??'unidades',proveedor_id:linea.proveedor_id??null,proveedor_texto:linea.proveedor_texto??'',indicaciones_compra:linea.indicaciones_compra??'',precio_unitario_rmb:linea.precio_unitario_rmb??'',eliminar_foto_planificacion:false};this.panel.set('editar');this.limpiar();}
  guardarEdicion():void{const linea=this.lineaEditada();if(!linea)return;const datos=this.datosLinea(this.edicionLinea);this.accion(this.api.actualizarLinea(linea.id_linea,datos,this.fotoEdicion),'Producto actualizado.',()=>{this.panel.set(null);this.lineaEditada.set(null);this.fotoEdicion=null;this.cargar();});}
  seleccionarFoto(event:Event,edicion=false):void{const archivo=(event.target as HTMLInputElement).files?.[0]??null;if(edicion){this.fotoEdicion=archivo;if(archivo)this.edicionLinea.eliminar_foto_planificacion=false;}else this.nuevaFoto=archivo;}
  cambiarBusqueda(valor:string):void{this.busquedaPlanificacion.set(valor);this.paginaPlanificacion.set(1);this.menuEstadoLinea.set(null);}
  cambiarFiltroEstado(valor:'todos'|EstadoPlanificacionLinea):void{this.filtroEstadoPlanificacion.set(valor);this.paginaPlanificacion.set(1);this.menuEstadoLinea.set(null);}
  exportarPdf():void{this.menuExportacion.set(false);this.descargar(this.api.exportarPlanificacionPdf(this.id),`planificacion_${this.pedido()?.numero_pedido??this.id}.pdf`);}
  exportarExcel():void{this.menuExportacion.set(false);this.descargar(this.api.exportarPlanificacionExcel(this.id),`planificacion_${this.pedido()?.numero_pedido??this.id}.xlsx`);}
  exportarResumenVigente():void{this.descargar(this.api.exportarResumenVigentePdf(this.id),`lista_formal_${this.pedido()?.numero_pedido??this.id}.pdf`);}
  imprimirPlanificacion():void{this.menuExportacion.set(false);document.body.classList.add('printing-planning');window.addEventListener('afterprint',()=>document.body.classList.remove('printing-planning'),{once:true});setTimeout(()=>window.print());}
  eliminar(linea: LineaPedido): void {
    this.pedirConfirmacion('Quitar producto', `¿Deseas quitar “${linea.descripcion}” del borrador?`, 'Quitar', () =>
      this.accion(this.api.eliminarLinea(linea.id_linea), 'El producto fue retirado del pedido.', () => this.cargar()));
  }
  alternarMenuEstado(idLinea:number):void{this.menuEstadoLinea.set(this.menuEstadoLinea()===idLinea?null:idLinea);}
  cambiarEstadoPlanificacion(linea: LineaPedido, estado: EstadoPlanificacionLinea): void {
    this.menuEstadoLinea.set(null);
    if(estado===linea.estado_planificacion)return;
    this.procesando.set(true);
    this.limpiar();
    this.api.cambiarEstadoPlanificacion(linea.id_linea,estado).pipe(finalize(()=>this.procesando.set(false))).subscribe({next:()=>this.cargar(),error:e=>this.fallo(e)});
  }
  referencia(linea: LineaPedido): void {
    this.pedirConfirmacion('Registrar precio de referencia', `Ingresa el precio de referencia para “${linea.descripcion}”.`, 'Guardar', precio => {
      if(Number(precio)<=0)return this.mostrarResultado('Precio no válido','Ingresa un precio mayor que cero.','error');
      this.accion(this.api.registrarReferencia(linea.id_linea,{precio_referencia_rmb:precio,disponible:true}),'El precio de referencia fue registrado correctamente.',()=>this.cargar());
    },{label:'Precio en RMB',type:'number',placeholder:'Ej. 12.50',required:true});
  }
  pasarGestion(): void { const lineas=this.activas(this.detalle()?.lineas); if(this.lineasNoPreparadasGestion().length) return this.error.set('Todos los productos deben tener un precio RMB mayor que cero y estar en estado Listo.'); const precios=lineas.map(l=>({id_linea:l.id_linea,precio_unitario_rmb:l.precio_unitario_rmb,proveedor_id:l.proveedor_id??null,proveedor_texto:l.proveedor_texto??''})); this.accion(this.api.pasarGestion(this.id,precios),'Pedido enviado a gestión con el agente.',()=>{this.panel.set(null);this.cargar();}); }
  crearSolicitud(): void { this.cotizacion={solicitud_id:0,id_linea:0,tipo:'nuevo_producto',cantidad_adicional:''};this.itemsCotizacionPendientes.set([]);this.panel.set('cotizacion');this.limpiar(); }
  abrirRegistroManual():void{const tipo=this.lineasParaAumentoManual().length?'aumento_cantidad':'nuevo_producto';this.registroManual={tipo,origen_producto:this.lineasParaAumentoManual().length?'existente':'nuevo',id_linea:null,descripcion_nueva:'',cantidad:'',unidad:'unidades',precio_unitario_rmb:'',proveedor_id:null,proveedor_texto:'',observacion:''};this.panel.set('cotizacionManual');this.limpiar();}
  cambiarTipoRegistroManual(tipo:'nuevo_producto'|'aumento_cantidad'):void{this.registroManual={tipo,origen_producto:this.lineasParaAumentoManual().length?'existente':'nuevo',id_linea:null,descripcion_nueva:'',cantidad:'',unidad:'unidades',precio_unitario_rmb:'',proveedor_id:null,proveedor_texto:'',observacion:''};this.limpiar();}
  cambiarOrigenRegistroManual(origen:'existente'|'nuevo'):void{this.registroManual={...this.registroManual,origen_producto:origen,id_linea:null,descripcion_nueva:'',unidad:'unidades',precio_unitario_rmb:'',proveedor_id:null,proveedor_texto:''};this.limpiar();}
  seleccionarLineaRegistroManual(idLinea:number|null):void{this.registroManual.id_linea=idLinea;const linea=this.lineasParaAumentoManual().find(l=>l.id_linea===idLinea);if(!linea){this.registroManual={...this.registroManual,descripcion_nueva:'',unidad:'unidades',precio_unitario_rmb:'',proveedor_id:null,proveedor_texto:''};return;}this.registroManual={...this.registroManual,descripcion_nueva:linea.descripcion,unidad:linea.unidad_texto||'unidades',precio_unitario_rmb:this.registroManual.tipo==='aumento_cantidad'?(linea.precio_unitario_rmb||''):'',proveedor_id:linea.proveedor_id??null,proveedor_texto:linea.proveedor_texto??''};}
  totalRegistroManual():number{return Number(this.registroManual.cantidad||0)*Number(this.registroManual.precio_unitario_rmb||0);}
  guardarRegistroManual():void{const f=this.registroManual;const requiereLinea=f.tipo==='aumento_cantidad'||(f.tipo==='nuevo_producto'&&f.origen_producto==='existente');if(requiereLinea&&!f.id_linea)return this.error.set('Selecciona el producto existente.');if(f.tipo==='nuevo_producto'&&f.origen_producto==='nuevo'&&!f.descripcion_nueva.trim())return this.error.set('Escribe el nombre o la descripción del producto.');if(Number(f.cantidad)<=0||Number(f.precio_unitario_rmb)<=0||!f.unidad.trim())return this.error.set('Completa la cantidad, unidad y precio acordado.');const {origen_producto,...campos}=f;const datos={...campos,id_linea:requiereLinea?f.id_linea:null,descripcion_nueva:f.tipo==='nuevo_producto'&&origen_producto==='nuevo'?f.descripcion_nueva.trim():'',proveedor_texto:f.proveedor_id?'':f.proveedor_texto.trim(),observacion:f.observacion.trim()};this.accion(this.api.registrarCotizacionManual(this.id,datos),'Cotización manual registrada y aprobada.',(r:any)=>{this.panel.set(null);this.vistaCotizaciones.set('historial');this.paginaCotizaciones.set(1);this.cotizacionAbierta.set(r?.solicitud?.id_solicitud??null);this.cargar();});}
  abrirAgregarProductos(s:SolicitudCotizacion):void{this.cotizacion={solicitud_id:s.id_solicitud,id_linea:0,tipo:'nuevo_producto',cantidad_adicional:''};this.itemsCotizacionPendientes.set([]);this.panel.set('cotizacion');this.limpiar();}
  cambiarVistaCotizaciones(vista:'activas'|'historial'):void{this.vistaCotizaciones.set(vista);this.filtroCotizaciones.set('todas');this.paginaCotizaciones.set(1);this.cotizacionAbierta.set(null);}
  cambiarFiltroCotizaciones(filtro:'todas'|'borrador'|'esperando'|'por_decidir'|'resuelta'):void{this.filtroCotizaciones.set(filtro);this.paginaCotizaciones.set(1);this.cotizacionAbierta.set(null);}
  irPaginaCotizaciones(pagina:number):void{if(pagina>=1&&pagina<=this.totalPaginasCotizaciones()){this.paginaCotizaciones.set(pagina);this.cotizacionAbierta.set(null);}}
  hastaCotizacion():number{return Math.min(this.paginaCotizaciones()*this.tamanoPaginaCotizaciones,this.cotizacionesFiltradas().length);}
  agregarItem(): void {
    const linea=this.activas(this.detalle()?.lineas).find(l=>l.id_linea===this.cotizacion.id_linea);
    if(!linea)return this.error.set('Selecciona un producto o una línea.');
    if(this.cotizacion.tipo==='aumento_cantidad'&&Number(this.cotizacion.cantidad_adicional)<=0)return this.error.set('Ingresa una cantidad adicional mayor que cero.');
    if(this.itemsCotizacionPendientes().some(item=>item.id_linea===linea.id_linea&&item.tipo===this.cotizacion.tipo))return this.error.set('Este producto ya fue añadido con el mismo tipo de consulta.');
    this.itemsCotizacionPendientes.update(items=>[...items,{id_linea:linea.id_linea,tipo:this.cotizacion.tipo,cantidad_adicional:this.cotizacion.tipo==='aumento_cantidad'?this.cotizacion.cantidad_adicional:undefined,descripcion:linea.descripcion}]);
    this.cotizacion={...this.cotizacion,id_linea:0,tipo:'nuevo_producto',cantidad_adicional:''};
    this.limpiar();
  }
  quitarItemPendiente(indice:number):void{this.itemsCotizacionPendientes.update(items=>items.filter((_,posicion)=>posicion!==indice));}
  cancelarCotizacion():void{this.panel.set(null);this.itemsCotizacionPendientes.set([]);this.cotizacion={solicitud_id:0,id_linea:0,tipo:'nuevo_producto',cantidad_adicional:''};this.limpiar();}
  terminarCotizacion():void{
    const items=this.itemsCotizacionPendientes();
    if(!items.length){if(this.cotizacion.solicitud_id)this.panel.set(null);else this.error.set('Añade al menos un producto antes de crear la cotización.');return;}
    const esNueva=!this.cotizacion.solicitud_id;
    this.procesando.set(true);this.limpiar();
    const solicitud$=this.cotizacion.solicitud_id?of({id_solicitud:this.cotizacion.solicitud_id}):this.api.crearSolicitud(this.id);
    solicitud$.pipe(
      switchMap(solicitud=>forkJoin(items.map(item=>{const datos:any={id_linea:item.id_linea,tipo:item.tipo};if(item.tipo==='aumento_cantidad')datos.cantidad_adicional=item.cantidad_adicional;return this.api.agregarItem(solicitud.id_solicitud,datos);})).pipe(map(()=>solicitud))),
      finalize(()=>this.procesando.set(false))
    ).subscribe({next:solicitud=>{this.panel.set(null);this.itemsCotizacionPendientes.set([]);this.vistaCotizaciones.set('activas');this.filtroCotizaciones.set('todas');this.paginaCotizaciones.set(1);this.cotizacionAbierta.set(solicitud.id_solicitud);this.cargar();this.mostrarResultado(esNueva?'Cotización creada':'Cotización actualizada',esNueva?'La cotización fue creada correctamente.':'Los productos fueron añadidos correctamente.');},error:e=>this.fallo(e)});
  }
  enviar(s: SolicitudCotizacion): void {
    this.procesando.set(true);this.limpiar();this.enlaceCopiado.set(false);
    this.api.enviarSolicitud(s.id_solicitud).pipe(finalize(()=>this.procesando.set(false))).subscribe({next:r=>{const url=r.url_formulario||`${location.origin}/cotizacion/formulario/${r.token_formulario}`;this.enlaceGenerado.set({url,expiracion:r.fecha_expiracion,tipo:'cotizacion',token:r.token_formulario});this.cargar();},error:e=>this.fallo(e)});
  }
  descargarQr():void{const canvas=document.querySelector<HTMLCanvasElement>('.quote-modal qrcode canvas');if(!canvas)return this.error.set('No se pudo descargar el código QR.');const enlace=document.createElement('a');enlace.href=canvas.toDataURL('image/png');enlace.download=`${this.enlaceGenerado()?.tipo==='confirmacion'?'confirmacion':'cotizacion'}_${this.pedido()?.numero_pedido||this.id}.png`;enlace.click();}
  descargarQrPdf():void{const token=this.enlaceGenerado()?.token;if(!token)return this.error.set('No se pudo preparar el PDF del enlace.');this.descargar(this.api.descargarAccesoCotizacionPdf(token),`cotizacion_${this.pedido()?.numero_pedido||this.id}_qr.pdf`);}
  async copiarEnlaceCotizacion():Promise<void>{const url=this.enlaceGenerado()?.url;if(!url)return;try{await navigator.clipboard.writeText(url);this.enlaceCopiado.set(true);setTimeout(()=>this.enlaceCopiado.set(false),2500);}catch{this.error.set('No se pudo copiar el enlace. Selecciónalo y cópialo manualmente.');}}
  async compartirCotizacion():Promise<void>{const enlace=this.enlaceGenerado();if(!enlace)return;try{if(navigator.share){await navigator.share({title:`Cotización ${this.pedido()?.numero_pedido||''}`.trim(),text:'Acceso al formulario de cotización',url:enlace.url});this.enlaceGenerado.set(null);this.mostrarResultado('Cotización enviada','El enlace de la cotización fue compartido correctamente.');return;}await navigator.clipboard.writeText(enlace.url);this.enlaceGenerado.set(null);this.mostrarResultado('Enlace listo para enviar','El navegador no permite compartir directamente; el enlace fue copiado para que puedas pegarlo en tu aplicación de mensajería.');}catch(e:any){if(e?.name!=='AbortError')this.fallo(e);}}
  verSolicitud(s: SolicitudCotizacion): void {if(this.cotizacionAbierta()===s.id_solicitud){this.cotizacionAbierta.set(null);return;}this.cotizacionAbierta.set(s.id_solicitud);this.actualizarCotizacionAbierta(true);}
  private actualizarCotizacionAbierta(mostrarError=false):void{
    const id=this.cotizacionAbierta();
    if(!id||this.actualizandoCotizacion||(!mostrarError&&document.hidden))return;
    this.actualizandoCotizacion=true;
    this.api.detalleSolicitud(id).pipe(finalize(()=>this.actualizandoCotizacion=false)).subscribe({next:d=>this.solicitudes.update(xs=>xs.map(x=>x.id_solicitud===d.id_solicitud?d:x)),error:e=>{if(mostrarError)this.fallo(e);}});
  }
  eliminarCotizacion(s:SolicitudCotizacion):void{
    this.pedirConfirmacion('Eliminar cotización',`¿Deseas eliminar la cotización #${s.id_solicitud}? Esta acción solo está disponible mientras permanezca vacía.`,'Eliminar',()=>this.accion(this.api.eliminarSolicitud(s.id_solicitud),'La cotización vacía fue eliminada.',()=>{this.cotizacionAbierta.set(null);this.cargar();}));
  }
  quitarProductoCotizacion(item:any):void{
    this.pedirConfirmacion('Quitar producto','¿Deseas quitar este producto de la cotización?','Quitar',()=>this.accion(this.api.eliminarItemCotizacion(item.id_item),'El producto fue retirado de la cotización.',()=>this.cargar()));
  }
  responder(item:any): void {
    this.pedirConfirmacion('Registrar respuesta del agente','Ingresa el precio informado por el agente.','Registrar',precio=>{
      if(Number(precio)<=0)return this.mostrarResultado('Precio no válido','Ingresa un precio mayor que cero.','error');
      this.accion(this.api.responderManual([{id_item:item.id_item,precio_unitario_rmb:precio,via_respuesta:'manual'}]),'La respuesta del agente fue registrada correctamente.',()=>this.cargar());
    },{label:'Precio en RMB',type:'number',placeholder:'Ej. 15.80',required:true});
  }
  decidir(item:any, aprobar:boolean): void {
    let motivo: string | undefined;
    if (!aprobar) {
      const disponible = item.ultima_ronda?.disponibilidad === 'disponible';
      if(disponible){
        this.pedirConfirmacion('Rechazar producto','Indica brevemente el motivo del rechazo.','Rechazar',valor=>this.accion(this.api.decidirItem(item.id_item,false,valor),'El producto fue rechazado.',()=>this.cargar()),{label:'Motivo',placeholder:'Escribe el motivo del rechazo',required:true});
        return;
      }
      motivo = `Producto descartado: ${this.disponibilidadTexto(item.ultima_ronda?.disponibilidad).toLowerCase()}.`;
    }
    this.accion(this.api.decidirItem(item.id_item,aprobar,motivo),aprobar?'Precio aprobado.':'Producto descartado.',()=>this.cargar());
  }
  abrirAprobacion(item:ItemCotizacion,editar=false):void{
    const linea=this.detalle()?.lineas.find(l=>l.id_linea===item.id_linea);
    const actual=Number(item.cantidad_linea||linea?.cantidad||0);
    const cantidad=editar?item.cantidad_despues_aprobacion:(item.tipo==='aumento_cantidad'?String(actual+Number(item.cantidad_adicional||0)):String(actual));
    this.itemAprobacion.set(item);this.editandoAprobacion.set(editar);
    this.aprobacion={cantidad_final:String(cantidad||''),unidad:item.unidad_aprobada||linea?.unidad_texto||'unidades',precio_unitario_rmb:item.precio_despues_aprobacion||item.ultima_ronda?.precio_unitario_rmb||'',proveedor_id:item.ultima_ronda?.proveedor_id??linea?.proveedor_id??null,proveedor_texto:item.proveedor_aprobado_texto||item.ultima_ronda?.proveedor_texto||linea?.proveedor_texto||'',observacion:item.observacion_aprobacion||''};
    this.panel.set('aprobacion');this.limpiar();
  }
  totalAprobacion():number{return Number(this.aprobacion.cantidad_final||0)*Number(this.aprobacion.precio_unitario_rmb||0);}
  lineaDelItem(item:ItemCotizacion):LineaPedido|undefined{return this.detalle()?.lineas.find(l=>l.id_linea===item.id_linea);}
  cantidadActualItem(item:ItemCotizacion):number{return Number(item.cantidad_linea||this.lineaDelItem(item)?.cantidad||0);}
  esAumentoConPrecioDiferente(item:ItemCotizacion):boolean{if(item.tipo!=='aumento_cantidad')return false;const actual=Number(item.precio_actual_linea||this.lineaDelItem(item)?.precio_unitario_rmb||0);const respondido=Number(item.ultima_ronda?.precio_unitario_rmb||0);return actual>0&&respondido>0&&actual!==respondido;}
  totalCompraSeparada(item:ItemCotizacion):number{return Number(item.cantidad_adicional||0)*Number(item.ultima_ronda?.precio_unitario_rmb||0);}
  cantidadCotizadaItem(item:ItemCotizacion):number{return Number(item.tipo==='aumento_cantidad'?item.cantidad_adicional:item.cantidad_linea)||0;}
  totalCotizadoItem(item:ItemCotizacion):number{return this.cantidadCotizadaItem(item)*Number(item.ultima_ronda?.precio_unitario_rmb||0);}
  verRespuestaCotizacion(item:ItemCotizacion):void{this.respuestaConsultada.set(item);}
  aprobarRespuestaCotizacion(item:ItemCotizacion):void{this.respuestaConsultada.set(null);this.abrirAprobacion(item);}
  rechazarRespuestaCotizacion(item:ItemCotizacion):void{this.respuestaConsultada.set(null);this.decidir(item,false);}
  registrarCompraSeparada(item:ItemCotizacion):void{const linea=this.lineaDelItem(item);this.pedirConfirmacion('Registrar compra separada',`El producto original conservará ${linea?.cantidad??item.cantidad_linea??0} unidades a ${linea?.precio_unitario_rmb??item.precio_actual_linea??0} RMB. Se creará otra compra por ${item.cantidad_adicional??0} unidades a ${item.ultima_ronda?.precio_unitario_rmb??0} RMB.`,'Continuar',()=>this.accion(this.api.registrarComoCompraSeparada(item.id_item),'La compra separada fue registrada sin modificar el producto original.',()=>{this.panel.set(null);this.itemAprobacion.set(null);this.cargar();}));}
  confirmarAprobacion():void{
    const item=this.itemAprobacion();if(!item)return;
    if(Number(this.aprobacion.cantidad_final)<=0||Number(this.aprobacion.precio_unitario_rmb)<=0||!this.aprobacion.unidad.trim())return this.error.set('Completa la cantidad, unidad y precio de la aprobación.');
    const datos={...this.aprobacion,proveedor_texto:this.aprobacion.proveedor_id?'':this.aprobacion.proveedor_texto.trim()};
    const operacion=this.editandoAprobacion()?this.api.actualizarAprobacion(item.id_item,datos):this.api.decidirItem(item.id_item,true,undefined,datos);
    this.accion(operacion,this.editandoAprobacion()?'Decisión actualizada.':'Producto aprobado.',()=>{this.panel.set(null);this.itemAprobacion.set(null);this.cargar();});
  }
  recotizar(item:any):void{this.accion(this.api.recotizarItem(item.id_item),'Nueva cotización creada con el producto.',()=>{this.vistaCotizaciones.set('activas');this.filtroCotizaciones.set('borrador');this.cargar();});}
  cerrar(s:SolicitudCotizacion):void{if((s.items_pendientes??0)>0)return this.error.set('Decide todos los productos antes de cerrar la cotización.');this.pedirConfirmacion('Cerrar cotización',`¿Deseas cerrar la cotización #${s.id_solicitud}? Quedará disponible como historial de solo lectura.`,'Cerrar',()=>this.accion(this.api.cerrarSolicitud(s.id_solicitud),'La cotización fue cerrada y archivada.',(r:any)=>{if(r?.confirmacion)this.mostrarConfirmacion(r.confirmacion);this.cotizacionAbierta.set(null);this.cargar();}));}
  mostrarConfirmacion(c:ConfirmacionCotizacion):void{const url=`${location.origin}/confirmacion/${c.token_publico}`;this.enlaceGenerado.set({url,expiracion:c.fecha_expiracion,tipo:'confirmacion'});}
  marcarEnviada(c:ConfirmacionCotizacion):void{this.accion(this.api.marcarConfirmacionEnviada(c.id_confirmacion),'Confirmación marcada como enviada.',()=>this.cargar());}
  nuevaVersion(c:ConfirmacionCotizacion):void{this.pedirConfirmacion('Generar nueva versión','Indica qué corrige esta nueva versión del documento.','Generar',nota=>this.accion(this.api.nuevaVersionConfirmacion(c.id_confirmacion,nota),'La nueva versión fue generada correctamente.',(n:ConfirmacionCotizacion)=>{this.mostrarConfirmacion(n);this.cargar();}),{label:'Motivo de la nueva versión',placeholder:'Describe brevemente la corrección',required:true});}
  lineasCotizables():LineaPedido[]{const lineas=this.activas(this.detalle()?.lineas);return this.cotizacion.tipo==='nuevo_producto'?lineas.filter(l=>l.agregada_post_gestion&&l.estado_incorporacion!=='aprobada'):lineas.filter(l=>l.estado_incorporacion==='aprobada');}
  cancelar(): void {this.pedirConfirmacion('Cancelar pedido','¿Deseas cancelar definitivamente este pedido? Esta acción no se puede revertir.','Cancelar pedido',()=>this.accion(this.api.cancelarPedido(this.id),'El pedido fue cancelado correctamente.',()=>this.cargar()));}
  activas(lineas: LineaPedido[]|undefined): LineaPedido[]{return (lineas??[]).filter(l=>l.estado_linea==='activa');}
  porRevisar():number{return this.activas(this.detalle()?.lineas).filter(l=>l.estado_planificacion==='por_revisar').length;}
  esPlanificacion(estado:string):boolean{return estado==='en_preparacion';}
  detallesExcel(): LineaPedido[]{return this.detalle()?.detalles_excel ?? this.activas(this.detalle()?.lineas).filter(l=>l.es_detalle_excel);}
  detallesEmbarcados(): LineaPedido[]{return this.detalle()?.detalles_embarcados ?? this.detallesExcel().filter(l=>l.estado_cumplimiento==='embarcada');}
  detallesEnBodega(): LineaPedido[]{return this.detalle()?.detalles_en_bodega ?? this.detallesExcel().filter(l=>l.estado_cumplimiento==='en_bodega');}
  detallesNoEntregados(): LineaPedido[]{return this.detalle()?.detalles_no_entregados ?? this.detallesExcel().filter(l=>l.estado_cumplimiento==='no_entregada');}
  listaFormal():LineaPedido[]{return [...this.armadoConfirmado(),...this.agregadasConfirmadas()];}
  cambiarEstadoExcel(estado:'todos'|'embarcada'|'en_bodega'|'no_entregada'):void{this.estadoExcel.set(estado);this.paginaExcel.set(1);}
  irPaginaExcel(pagina:number):void{if(pagina>=1&&pagina<=this.totalPaginasExcel())this.paginaExcel.set(pagina);}
  irPaginaPlanificacion(pagina:number):void{if(pagina>=1&&pagina<=this.totalPaginasPlanificacion()){this.paginaPlanificacion.set(pagina);this.menuEstadoLinea.set(null);}}
  irPaginaArmadoConfirmado(pagina:number):void{if(pagina>=1&&pagina<=this.totalPaginasArmadoConfirmado())this.paginaArmadoConfirmado.set(pagina);}
  irPaginaAgregadasConfirmado(pagina:number):void{if(pagina>=1&&pagina<=this.totalPaginasAgregadasConfirmado())this.paginaAgregadasConfirmado.set(pagina);}
  irPaginaArmadoGestion(pagina:number):void{if(pagina>=1&&pagina<=this.totalPaginasArmadoGestion())this.paginaArmadoGestion.set(pagina);}
  irPaginaAgregadasGestion(pagina:number):void{if(pagina>=1&&pagina<=this.totalPaginasAgregadasGestion())this.paginaAgregadasGestion.set(pagina);}
  hastaFilaExcel():number{return Math.min(this.paginaExcel()*this.tamanoPaginaExcel,this.filasExcelVisibles().length);}
  hastaLineaPlanificacion():number{return Math.min(this.paginaPlanificacion()*this.tamanoPaginaPlanificacion,this.lineasPlanificacion().length);}
  estadoPlanificacionTexto(estado:EstadoPlanificacionLinea):string{return ({por_revisar:'Por revisar',listo:'Listo'} as const)[estado];}
  hastaLineaArmadoConfirmado():number{return Math.min(this.paginaArmadoConfirmado()*this.tamanoPaginaConfirmado,this.armadoConfirmado().length);}
  hastaLineaAgregadaConfirmado():number{return Math.min(this.paginaAgregadasConfirmado()*this.tamanoPaginaConfirmado,this.agregadasConfirmadas().length);}
  hastaLineaArmadoGestion():number{return Math.min(this.paginaArmadoGestion()*this.tamanoPaginaGestion,this.armadoGestion().length);}
  hastaLineaAgregadaGestion():number{return Math.min(this.paginaAgregadasGestion()*this.tamanoPaginaGestion,this.agregadasGestion().length);}
  nombreProveedor(id:number|null|undefined):string{return this.proveedores().find(p=>p.id_proveedor===id)?.codigo_tienda??'Sin vincular';}
  proveedorLinea(l:LineaPedido):string{return l.proveedor_texto?.trim() || this.nombreProveedor(l.proveedor_id);}
  nombreAgente(id:number|null|undefined):string{return this.agentes().find(a=>a.id_agente===id)?.nombre??'No encontrado';}
  estadoTexto(v:string):string{return ({en_preparacion:'Planificando',en_gestion_con_agente:'En Gestión',confirmado:'Confirmado',cancelado:'Cancelado',borrador:'Borrador',enviada:'Enviada',cotizada:'Cotizada',cerrada:'Cerrada'} as any)[v]??v;}
  disponibilidadTexto(v:string):string{return ({agotado:'Agotado',no_encontrado:'No encontrado',disponible:'Disponible'} as any)[v]??v;}
  clasificacionCotizacion(s:SolicitudCotizacion):'borrador'|'esperando'|'por_decidir'|'resuelta'{if(s.estado==='borrador')return'borrador';if((s.total_items??0)>0&&(s.items_pendientes??0)===0)return'resuelta';if(s.estado==='enviada')return'esperando';return'por_decidir';}
  estadoCotizacionTexto(s:SolicitudCotizacion):string{return ({borrador:'Borrador',esperando:'Esperando respuesta',por_decidir:'Respuesta recibida',resuelta:'Resuelta'} as const)[this.clasificacionCotizacion(s)];}
  tipoTexto(v:string):string{return ({nuevo_producto:'Producto nuevo',aumento_cantidad:'Aumento de cantidad',recotizacion:'Recotización',registro_directo:'Precio negociado'} as any)[v]??v;}
  estadoMercaderia(v:string|null|undefined):string{return ({embarcada:'En contenedor',en_bodega:'En bodega China',no_entregada:'No entregado'} as any)[v||'']??'Sin estado';}
  fuentesExcel(l:LineaPedido):string{const nombres:Record<string,string>={cotizacion_interna:'Cotización RMB',packing_list:'Packing List',invoice:'Invoice',estado:'Estado de mercadería'};const fuentes=[...new Set((l.origenes_excel??[]).map(o=>nombres[o.tipo_fuente]??o.tipo_fuente))];return fuentes.join(' · ')||'Origen no registrado';}
  detalleFuentesExcel(l:LineaPedido):string{const nombres:Record<string,string>={cotizacion_interna:'Cotización RMB',packing_list:'Packing List',invoice:'Invoice',estado:'Estado de mercadería'};return (l.origenes_excel??[]).map(o=>`${nombres[o.tipo_fuente]??o.tipo_fuente}: ${o.pestana_origen}, fila ${o.numero_fila_origen}`).join('\n');}
  nombreFuenteExcel(tipo:string):string{return ({cotizacion_interna:'Cotización RMB',packing_list:'Packing List',invoice:'Invoice',estado:'Estado de mercadería'} as Record<string,string>)[tipo]??tipo;}
  private prepararLineaNueva():void{this.nuevaLinea={descripcion_nueva:'',producto_id:null,cantidad:'0',unidad_texto:'unidades',proveedor_id:null,proveedor_texto:'',indicaciones_compra:'',precio_unitario_rmb:''};this.productoInventarioSeleccionado.set(null);this.nuevaFoto=null;this.cerrarDetalleProducto();}
  private datosLinea(formulario:Record<string,unknown>):Record<string,unknown>{const datos={...formulario};if(!datos['precio_unitario_rmb'])delete datos['precio_unitario_rmb'];return datos;}
  private pedirConfirmacion(titulo:string,mensaje:string,confirmText:string,accion:(valor:string)=>void,campo?:{label:string;type?:'text'|'number';placeholder?:string;required?:boolean}):void{
    this.accionDialogo=accion;
    this.dialogo.set({title:titulo,message:mensaje,type:'confirm',confirmText,inputLabel:campo?.label,inputType:campo?.type,inputPlaceholder:campo?.placeholder,inputRequired:campo?.required});
  }
  aceptarDialogo(valor:string):void{
    if(this.dialogo()?.type==='confirm'&&this.accionDialogo){const accion=this.accionDialogo;this.dialogo.set(null);this.accionDialogo=null;accion(valor);return;}
    this.cerrarDialogo();
  }
  cerrarDialogo():void{if(this.procesando())return;this.dialogo.set(null);this.accionDialogo=null;}
  private mostrarResultado(titulo:string,mensaje:string,tipo:ActionDialogType='success'):void{this.accionDialogo=null;this.dialogo.set({title:titulo,message:mensaje,type:tipo,confirmText:'Aceptar'});}
  private accion(obs:any,mensaje:string,listo:(r?:any)=>void):void{this.procesando.set(true);this.limpiar();obs.pipe(finalize(()=>this.procesando.set(false))).subscribe({next:(r:any)=>{listo(r);this.mostrarResultado('Operación completada',mensaje);},error:(e:any)=>this.fallo(e)});}
  private descargar(obs:any,nombre:string):void{this.procesando.set(true);this.limpiar();obs.pipe(finalize(()=>this.procesando.set(false))).subscribe({next:(archivo:Blob)=>{const url=URL.createObjectURL(archivo);const enlace=document.createElement('a');enlace.href=url;enlace.download=nombre;enlace.click();URL.revokeObjectURL(url);this.mostrarResultado('Archivo generado','El archivo se descargó correctamente.');},error:(e:any)=>this.fallo(e)});}
  private limpiar():void{this.error.set('');this.exito.set('');}
  private fallo(e:any):void{const mensaje=e?.error?.error||this.extraerError(e?.error)||'No se pudo completar la operación.';this.error.set(mensaje);this.mostrarResultado('No se pudo completar la acción',mensaje,'error');}
  private extraerError(v:any):string{if(!v||typeof v!=='object')return'';const x=Object.values(v)[0];return Array.isArray(x)?String(x[0]):String(x??'');}
}
