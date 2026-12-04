import { CommonModule } from '@angular/common';
import { Component, computed, HostListener, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { finalize, forkJoin, Observable } from 'rxjs';
import { CategoriaCatalogo, CodigoPresentacion, DetalleAbastecimientoCatalogo, GtinAutorizado, IdentificacionCatalogo, IdentificacionEscaneada, PedidoCatalogacion, PresentacionProducto, ProductoCatalogo, VinculoCatalogacion } from '../../../../core/models/catalog.models';
import { CompraProductoInventario, DetalleInventario } from '../../../../core/models/inventory.models';
import { FamiliaPredictiva } from '../../../../core/models/forecasting.models';
import { CatalogService } from '../../../../core/services/catalog.service';
import { InventoryService } from '../../../../core/services/inventory.service';
import { ForecastingService } from '../../../../core/services/forecasting.service';
import { TokenService } from '../../../../core/services/token.service';
import { ActionDialogComponent, ActionDialogType } from '../../../../shared/components/action-dialog/action-dialog.component';
import { BarcodePreviewComponent } from './barcode-preview.component';

type Panel = 'producto' | 'editar-producto' | 'presentacion' | 'editar-presentacion' | 'foto' | 'codigo' | 'corregir-codigo' | null;

interface GrupoIdentificaciones {
  producto_id: number;
  producto_nombre: string;
  producto_activo: boolean;
  categoria_nombre: string;
  asignados: number;
  items: IdentificacionCatalogo[];
}

interface DialogoCatalogo {
  title: string;
  message: string;
  type: ActionDialogType;
  confirmText: string;
  cancelText: string;
}

@Component({
  selector: 'app-catalog',
  standalone: true,
  imports: [CommonModule, FormsModule, BarcodePreviewComponent, ActionDialogComponent],
  templateUrl: './catalog.component.html',
  styleUrl: './catalog.component.scss',
})
export class CatalogComponent implements OnInit {
  private readonly api = inject(CatalogService);
  private readonly inventoryApi = inject(InventoryService);
  private readonly forecastingApi = inject(ForecastingService);
  private readonly token = inject(TokenService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private enlaceProductoProcesado = false;

  readonly productos = signal<ProductoCatalogo[]>([]);
  readonly categorias = signal<CategoriaCatalogo[]>([]);
  readonly familiasPredictivas = signal<FamiliaPredictiva[]>([]);
  readonly identificaciones = signal<IdentificacionCatalogo[]>([]);
  readonly gtins = signal<GtinAutorizado[]>([]);
  readonly cargando = signal(true);
  readonly guardando = signal(false);
  readonly error = signal('');
  readonly exito = signal('');
  readonly dialogo = signal<DialogoCatalogo | null>(null);
  readonly procesandoDialogo = signal(false);
  private accionPendiente: (() => void) | null = null;
  readonly vista = signal<'catalogo' | 'categorias' | 'codigos' | 'pedido'>('catalogo');
  readonly panel = signal<Panel>(null);
  readonly detalle = signal<ProductoCatalogo | null>(null);
  readonly inventarioDetalle = signal<DetalleInventario | null>(null);
  readonly ultimaCompra = signal<CompraProductoInventario | null>(null);
  readonly presentacionSeleccionada = signal<Record<number, number>>({});
  readonly busqueda = signal('');
  readonly categoriaFiltro = signal<number | null>(null);
  readonly mostrarInactivos = signal(false);
  readonly codigosCargando = signal(false);
  readonly codigoBusqueda = signal('');
  readonly codigoSimbologia = signal('');
  readonly soloPendientes = signal(false);
  readonly paginaCodigos = signal(1);
  readonly tamanoPaginaCodigos = 7;
  readonly seleccionCodigos = signal<Record<number, boolean>>({});
  readonly copiasCodigos = signal<Record<number, number>>({});
  readonly resultadoEscaneo = signal<IdentificacionEscaneada | null>(null);
  readonly pagina = signal(1);
  readonly tamanoPagina = 10;
  readonly esAdmin = computed(() => this.token.usuarioActual()?.nombre_rol === 'ADMINISTRADOR');
  readonly unidadesBase = ['Pieza', 'Unidad', 'Set', 'Par', 'Bolsa', 'Bolsita', 'Paquete', 'Rollo'];
  readonly tiposEmpaque = ['Paquete', 'Caja', 'Caja máster', 'Bulto', 'Cajón'];
  readonly nivelesEmpaque: Record<string, number> = { Paquete: 1, Caja: 2, 'Caja máster': 3, Bulto: 4, Cajón: 4 };
  readonly gtinsDisponibles = computed(() => this.gtins().filter(g => g.estado === 'disponible'));

  nuevoProducto = this.productoVacio();
  fotoPrincipalArchivo:File|null=null;
  fotoPrincipalPreview='';
  fotosGaleriaArchivos:File[]=[];
  fotosGaleriaPreviews:string[]=[];
  editarProductoForm = { nombre: '', categoria_principal_id: 0, categoria_id: 0, familia_predictiva_id: null as number | null, descripcion: '', etiquetasTexto: '' };
  fotoEdicionArchivo:File|null=null;
  fotoEdicionPreview='';
  nuevaCategoria = { nombre: '', categoria_padre_id: null as number | null };
  categoriaEditando: number | null = null;
  editarCategoriaForm = { nombre: '', categoria_padre_id: null as number | null };
  nuevaPresentacion = this.presentacionVacia();
  presentacionEditando: PresentacionProducto | null = null;
  editarPresentacionForm = { nombre: '', presentacion_contenida_id: null as number | null, cantidad_contenida: 1, precio_lista_bs: '' as string | null, activa: true };
  nuevaFoto = { archivo_url: '', es_principal: false, orden: 0 };
  presentacionCodigo: PresentacionProducto | null = null;
  codigoCorrigiendo: CodigoPresentacion | null = null;
  codigoForm = { gtin_id: 0 };
  correccionForm = { motivo: '', gtin_id: 0 };
  gtinsTexto = '';
  escaneoValor = '';
  readonly pedidosCatalogacion=signal<PedidoCatalogacion[]>([]);
  readonly pedidoCatalogacion=signal<any|null>(null);
  readonly lineaCatalogacion=signal<DetalleAbastecimientoCatalogo|null>(null);
  readonly revisionIngreso=signal<any|null>(null);
  readonly productoContextualP3=signal<ProductoCatalogo|null>(null);
  readonly inventarioSeleccionadoP3=signal<DetalleInventario|null>(null);
  pedidoBusqueda='';
  readonly vinculoEditando=signal<VinculoCatalogacion|null>(null);motivoCorreccionVinculo='';
  vinculoForm={producto_id:0,observacion:''};
  justificacionIncidencias=''; filasIngreso:{presentacion_id:number;cantidad:number}[]=[];

  readonly categoriasPrincipales = computed(() => this.categorias().filter(c => !c.categoria_padre_id));
  readonly categoriasActivas = computed(() => this.categorias().filter(c => c.activa));
  readonly productosFiltrados = computed(() => {
    const q = this.busqueda().trim().toLowerCase();
    return this.productos().filter(p => {
      const texto = `${p.nombre} ${p.descripcion || ''} ${p.categoria_nombre} ${p.etiquetas.join(' ')}`.toLowerCase();
      const categoria = this.categoriaFiltro();
      return (!q || texto.includes(q))
        && (!categoria || p.categoria_id === categoria || p.categoria_padre_id === categoria)
        && (this.mostrarInactivos() || p.activo);
    });
  });

  @HostListener('document:keydown.escape')
  cerrarModalConEscape(): void {
    if (this.panel()) { this.cerrarPanel(); return; }
    if (this.detalle()) this.cerrarDetalle();
  }
  readonly totalPaginas = computed(() => Math.max(1, Math.ceil(this.productosFiltrados().length / this.tamanoPagina)));
  readonly productosPagina = computed(() => {
    const actual = Math.min(this.pagina(), this.totalPaginas());
    return this.productosFiltrados().slice((actual - 1) * this.tamanoPagina, actual * this.tamanoPagina);
  });
  readonly paginas = computed(() => Array.from({ length: this.totalPaginas() }, (_, i) => i + 1));
  readonly activos = computed(() => this.productos().filter(p => p.activo).length);
  readonly pendientesPrecio = computed(() => this.productos().filter(p => !p.presentacion_base?.precio_lista_bs).length);
  readonly pendientesCodigo = computed(() => this.productos().filter(p => p.presentacion_base?.codigo_estado === 'pendiente').length);
  readonly sinFamiliaPredictiva = computed(() => this.productos().filter(p => p.activo && !p.familia_predictiva_id).length);
  readonly identificacionesAgrupadas = computed<GrupoIdentificaciones[]>(() => {
    const grupos = new Map<number, GrupoIdentificaciones>();
    for (const item of this.identificaciones()) {
      let grupo = grupos.get(item.producto_id);
      if (!grupo) {
        grupo = {
          producto_id: item.producto_id,
          producto_nombre: item.producto_nombre,
          producto_activo: item.producto_activo,
          categoria_nombre: item.categoria_nombre,
          asignados: 0,
          items: [],
        };
        grupos.set(item.producto_id, grupo);
      }
      grupo.items.push(item);
      if (item.codigo) grupo.asignados += 1;
    }
    return [...grupos.values()];
  });
  readonly totalPaginasCodigos = computed(() => Math.max(1, Math.ceil(this.identificacionesAgrupadas().length / this.tamanoPaginaCodigos)));
  readonly identificacionesAgrupadasPagina = computed(() => {
    const actual = Math.min(this.paginaCodigos(), this.totalPaginasCodigos());
    return this.identificacionesAgrupadas().slice((actual - 1) * this.tamanoPaginaCodigos, actual * this.tamanoPaginaCodigos);
  });

  ngOnInit(): void { this.cargar(); this.cargarFamiliasPredictivas(); this.cargarCodigos(); this.cargarGtins(); }

  cargarFamiliasPredictivas(): void {
    if (!this.esAdmin()) return;
    this.forecastingApi.listarFamilias().subscribe({
      next: respuesta => this.familiasPredictivas.set(respuesta.familias),
      error: error => this.fallo(error),
    });
  }

  cargar(): void {
    this.cargando.set(true);
    forkJoin({ productos: this.api.listarProductos(undefined, undefined, true), categorias: this.api.listarCategorias(true) })
      .pipe(finalize(() => this.cargando.set(false)))
      .subscribe({
        next: r => {
          this.productos.set(r.productos.productos);
          this.categorias.set(r.categorias.categorias);
          const selecciones: Record<number, number> = {};
          for (const p of r.productos.productos) if (p.presentacion_base) selecciones[p.id_producto] = p.presentacion_base.id_presentacion;
          this.presentacionSeleccionada.set(selecciones);
          if (!this.enlaceProductoProcesado) {
            this.enlaceProductoProcesado = true;
            const productoId = Number(this.route.snapshot.queryParamMap.get('producto'));
            const producto = r.productos.productos.find(p => p.id_producto === productoId);
            if (producto) this.verDetalle(producto);
          }
        },
        error: e => this.fallo(e),
      });
  }

  cambiarVista(vista: 'catalogo' | 'categorias' | 'codigos' | 'pedido'): void { this.vista.set(vista); this.cerrarPanel(); this.limpiarMensajes(); if (vista === 'codigos') { this.paginaCodigos.set(1); this.cargarCodigos(); this.cargarGtins(); } if(vista==='pedido')this.buscarPedidos(); }
  actualizarBusqueda(event: Event): void { this.busqueda.set((event.target as HTMLInputElement).value); this.pagina.set(1); }
  seleccionarCategoria(event: Event): void { const v = (event.target as HTMLSelectElement).value; this.categoriaFiltro.set(v ? Number(v) : null); this.pagina.set(1); }
  alternarInactivos(): void { this.mostrarInactivos.update(v => !v); this.pagina.set(1); }
  irPagina(p: number): void { if (p >= 1 && p <= this.totalPaginas()) this.pagina.set(p); }
  hastaProducto():number{return Math.min(this.pagina()*this.tamanoPagina,this.productosFiltrados().length);}
  seleccionarPresentacion(productoId: number, event: Event): void { const id = Number((event.target as HTMLSelectElement).value); this.presentacionSeleccionada.update(m => ({ ...m, [productoId]: id })); }
  presentacionVisible(producto: ProductoCatalogo): PresentacionProducto | null {
    const id = this.presentacionSeleccionada()[producto.id_producto];
    return producto.presentaciones?.find(p => p.id_presentacion === id) || producto.presentacion_base || null;
  }

  cargarCodigos(): void {
    this.codigosCargando.set(true);
    this.api.listarCodigos(this.codigoBusqueda(), this.codigoSimbologia(), this.soloPendientes(), this.mostrarInactivos())
      .pipe(finalize(() => this.codigosCargando.set(false)))
      .subscribe({ next: r => { this.identificaciones.set(r.identificaciones); this.paginaCodigos.set(Math.min(this.paginaCodigos(), this.totalPaginasCodigos())); }, error: e => this.fallo(e) });
  }
  cargarGtins(): void { this.api.listarGtins().subscribe({ next: r => this.gtins.set(r.gtins), error: e => this.fallo(e) }); }
  registrarGtins(): void {
    const valores = this.gtinsTexto.split(/[\s,;]+/).map(v => v.trim()).filter(Boolean);
    if (!valores.length) return this.mostrarResultado('Datos incompletos', 'Ingresa al menos un código EAN-13.', 'error');
    this.ejecutar(this.api.registrarGtins(valores, ''), 'Códigos EAN-13 registrados correctamente.', () => {
      this.gtinsTexto = ''; this.cargarGtins();
    });
  }
  buscarCodigos(event?: Event): void { if (event) this.codigoBusqueda.set((event.target as HTMLInputElement).value); this.paginaCodigos.set(1); this.cargarCodigos(); }
  filtrarSimbologia(event: Event): void { this.codigoSimbologia.set((event.target as HTMLSelectElement).value); this.paginaCodigos.set(1); this.cargarCodigos(); }
  alternarPendientes(): void { this.soloPendientes.update(v => !v); this.paginaCodigos.set(1); this.cargarCodigos(); }
  irPaginaCodigos(pagina:number):void{if(pagina>=1&&pagina<=this.totalPaginasCodigos())this.paginaCodigos.set(pagina);}
  hastaProductoCodigo():number{return Math.min(this.paginaCodigos()*this.tamanoPaginaCodigos,this.identificacionesAgrupadas().length);}
  seleccionado(id: number): boolean { return !!this.seleccionCodigos()[id]; }
  alternarSeleccion(id: number): void {
    this.seleccionCodigos.update(actual => ({ ...actual, [id]: !actual[id] }));
    if (!this.copiasCodigos()[id]) this.copiasCodigos.update(actual => ({ ...actual, [id]: 1 }));
  }
  cambiarCopias(id: number, event: Event): void { this.copiasCodigos.update(actual => ({ ...actual, [id]: Math.max(1, Number((event.target as HTMLInputElement).value) || 1) })); }

  abrirNuevoProducto(): void { if (!this.esAdmin()) return; this.limpiarImagenesNuevaFicha(); this.nuevoProducto = this.productoVacio(); this.panel.set('producto'); this.detalle.set(null); }
  nuevoDesdeCualquierVista(): void { this.cambiarVista('catalogo'); this.abrirNuevoProducto(); }
  verDetalle(producto: ProductoCatalogo): void {
    this.inventarioDetalle.set(null);
    this.ultimaCompra.set(null);
    forkJoin({
      producto: this.api.detalleProducto(producto.id_producto),
      inventario: this.api.inventarioProducto(producto.id_producto),
      compras: this.inventoryApi.compras(producto.id_producto),
    }).subscribe({
      next: r => { this.detalle.set(r.producto); this.inventarioDetalle.set(r.inventario as DetalleInventario); this.ultimaCompra.set(r.compras.compras[0]??null); this.panel.set(null); },
      error: e => this.fallo(e),
    });
  }
  cerrarDetalle(): void { this.detalle.set(null); this.inventarioDetalle.set(null); this.ultimaCompra.set(null); this.cerrarPanel(); }
  irInventario(accion: 'ver' | 'apertura' | 'configuracion' | 'perdida' = 'ver'): void {
    const producto = this.detalle();
    if (producto) this.irInventarioProducto(producto.id_producto, accion);
  }
  irInventarioProducto(productoId:number,accion:'ver'|'apertura'|'configuracion'|'perdida'='ver'):void{this.router.navigate(['/dashboard/inventario'],{queryParams:{producto:productoId,accion}});}
  abrirDesdePedido():void{this.productoContextualP3.set(null);this.inventarioSeleccionadoP3.set(null);this.vinculoForm={producto_id:0,observacion:''};this.cambiarVista('pedido');}
  irIngresoMercaderia(): void { const producto=this.detalle();if(!producto)return;this.productoContextualP3.set(producto);this.vinculoForm={producto_id:producto.id_producto,observacion:''};this.cerrarDetalle();this.cambiarVista('pedido'); }
  quitarProductoContextualP3():void{this.productoContextualP3.set(null);if(!this.lineaCatalogacion()?.catalogacion?.vinculos?.length)this.vinculoForm={producto_id:0,observacion:''};}
  cerrarPanel(): void { if(this.panel()==='producto')this.limpiarImagenesNuevaFicha();if(this.panel()==='editar-producto')this.limpiarFotoEdicion();this.panel.set(null); this.presentacionEditando = null; }

  crearProducto(): void {
    if (!this.nuevoProducto.nombre.trim() || !this.nuevoProducto.categoria_principal_id || !this.nuevoProducto.categoria_id) return this.mostrarResultado('Datos incompletos', 'Completa nombre, categoría principal y clasificación.', 'error');
    const payload = { nombre:this.nuevoProducto.nombre, categoria_id:Number(this.nuevoProducto.categoria_id), familia_predictiva_id:this.nuevoProducto.familia_predictiva_id, presentacion_base:this.nuevoProducto.presentacion_base, descripcion:this.nuevoProducto.descripcion };
    this.pedirConfirmacion('Crear producto', `Se registrará la ficha de “${this.nuevoProducto.nombre.trim()}”. La cantidad inicial se confirmará posteriormente desde Inventario.`, 'Crear producto', () =>
      this.ejecutar(this.api.crearProducto(payload,this.fotoPrincipalArchivo,this.fotosGaleriaArchivos), 'El producto fue registrado correctamente.', d => { this.limpiarImagenesNuevaFicha();this.nuevoProducto = this.productoVacio(); this.panel.set(null); this.recargarYVer(d); })
    );
  }
  abrirEditarProducto(): void {
    const p = this.detalle(); if (!p || !this.esAdmin()) return;
    this.limpiarFotoEdicion();
    this.editarProductoForm = { nombre: p.nombre, categoria_principal_id: p.categoria_padre_id || p.categoria_id, categoria_id: p.categoria_id, familia_predictiva_id: p.familia_predictiva_id ?? null, descripcion: p.descripcion || '', etiquetasTexto: p.etiquetas.join(', ') };
    this.panel.set('editar-producto');
  }
  guardarProducto(): void {
    const p = this.detalle(); if (!p) return;
    this.ejecutar(this.api.actualizarProducto(p.id_producto, { nombre:this.editarProductoForm.nombre, categoria_id:Number(this.editarProductoForm.categoria_id), familia_predictiva_id:this.editarProductoForm.familia_predictiva_id, descripcion:this.editarProductoForm.descripcion, etiquetas:this.etiquetas(this.editarProductoForm.etiquetasTexto) },this.fotoEdicionArchivo), 'Ficha actualizada.', d => { this.limpiarFotoEdicion();this.panel.set(null); this.recargarYVer(d); });
  }
  desactivarProducto(producto: ProductoCatalogo): void {
    if (!this.esAdmin()) return;
    this.pedirConfirmacion('Desactivar producto', `¿Deseas desactivar “${producto.nombre}”? Se conservará todo su historial.`, 'Desactivar', () =>
      this.ejecutar(this.api.desactivarProducto(producto.id_producto), 'El producto fue desactivado correctamente.', d => this.recargarYVer(d))
    );
  }

  crearCategoria(): void {
    if (!this.nuevaCategoria.nombre.trim()) return this.mostrarResultado('Datos incompletos', 'Escribe el nombre de la categoría.', 'error');
    this.ejecutar(this.api.crearCategoria(this.nuevaCategoria), 'Categoría registrada.', () => { this.nuevaCategoria = { nombre: '', categoria_padre_id: null }; this.cargar(); });
  }
  editarCategoria(c: CategoriaCatalogo): void { this.categoriaEditando = c.id_categoria; this.editarCategoriaForm = { nombre: c.nombre, categoria_padre_id: c.categoria_padre_id ?? null }; }
  guardarCategoria(c: CategoriaCatalogo): void {
    this.ejecutar(this.api.actualizarCategoria(c.id_categoria, this.editarCategoriaForm), 'Categoría actualizada.', () => { this.categoriaEditando = null; this.cargar(); });
  }
  desactivarCategoria(c: CategoriaCatalogo): void {
    this.pedirConfirmacion('Desactivar categoría', `¿Deseas desactivar la categoría “${c.nombre}”?`, 'Desactivar', () =>
      this.ejecutar(this.api.desactivarCategoria(c.id_categoria), 'La categoría fue desactivada correctamente.', () => this.cargar())
    );
  }

  abrirPresentacion(): void {
    this.nuevaPresentacion = this.presentacionVacia();
    this.panel.set('presentacion');
  }
  agregarPresentacion(): void {
    const p = this.detalle(); if (!p) return;
    if (!this.nuevaPresentacion.nombre) return this.mostrarError('Selecciona el tipo de empaque.');
    if (!this.nuevaPresentacion.presentacion_contenida_id) return this.mostrarError('Selecciona qué presentación contiene.');
    const data = { nombre: this.nuevaPresentacion.nombre, presentacion_contenida_id: Number(this.nuevaPresentacion.presentacion_contenida_id), cantidad_contenida: Number(this.nuevaPresentacion.cantidad_contenida) };
    this.ejecutar(this.api.agregarPresentacion(p.id_producto, data), 'Presentación agregada.', d => { this.panel.set(null); this.recargarYVer(d); });
  }
  abrirEditarPresentacion(p: PresentacionProducto): void {
    this.presentacionEditando = p;
    this.editarPresentacionForm = { nombre: p.nombre, presentacion_contenida_id: p.presentacion_contenida_id ?? null, cantidad_contenida: p.cantidad_contenida, precio_lista_bs: p.precio_lista_bs ?? '', activa: p.activa };
    this.panel.set('editar-presentacion');
  }
  guardarPresentacion(): void {
    if (!this.presentacionEditando) return;
    const data: any = { nombre: this.editarPresentacionForm.nombre, activa: this.editarPresentacionForm.activa };
    if (this.presentacionEditando.es_base) data.precio_lista_bs = this.editarPresentacionForm.precio_lista_bs || null;
    if (!this.presentacionEditando.es_base) { data.presentacion_contenida_id = Number(this.editarPresentacionForm.presentacion_contenida_id); data.cantidad_contenida = Number(this.editarPresentacionForm.cantidad_contenida); }
    this.ejecutar(this.api.actualizarPresentacion(this.presentacionEditando.id_presentacion, data), 'Presentación actualizada.', d => { this.panel.set(null); this.presentacionEditando = null; this.recargarYVer(d); });
  }
  desactivarPresentacion(p: PresentacionProducto): void {
    this.pedirConfirmacion('Desactivar presentación', `¿Deseas desactivar la presentación “${p.nombre}”?`, 'Desactivar', () =>
      this.ejecutar(this.api.desactivarPresentacion(p.id_presentacion), 'La presentación fue desactivada correctamente.', d => this.recargarYVer(d))
    );
  }

  abrirFoto(): void { this.nuevaFoto = { archivo_url: '', es_principal: !(this.detalle()?.fotos?.length), orden: this.detalle()?.fotos?.length || 0 }; this.panel.set('foto'); }
  agregarFoto(): void { const p = this.detalle(); if (!p) return; this.ejecutar(this.api.agregarFoto(p.id_producto, this.nuevaFoto), 'Fotografía agregada.', d => { this.panel.set(null); this.recargarYVer(d); }); }
  principal(idFoto: number): void { const p = this.detalle(); if (p) this.ejecutar(this.api.marcarFotoPrincipal(p.id_producto, idFoto), 'Fotografía principal actualizada.', d => this.recargarYVer(d)); }
  eliminarFoto(idFoto: number): void { const p = this.detalle(); if (!p) return; this.pedirConfirmacion('Quitar fotografía', '¿Deseas quitar esta fotografía de la ficha del producto?', 'Quitar', () => this.ejecutar(this.api.eliminarFoto(p.id_producto, idFoto), 'La fotografía fue retirada correctamente.', d => this.recargarYVer(d))); }

  buscarPedidos():void{this.api.listarPedidosCatalogacion(this.pedidoBusqueda,'por_catalogar').subscribe({next:r=>this.pedidosCatalogacion.set(r.pedidos),error:e=>this.fallo(e)});}
  marcaCatalogoLegible(marca:string):string{return ({por_catalogar:'Por catalogar',en_proceso:'En proceso',catalogado:'Catalogado'} as Record<string,string>)[marca]||marca.replaceAll('_',' ');}
  abrirPedidoP3(id:number):void{this.api.detallePedidoCatalogacion(id,'por_catalogar').subscribe({next:r=>{this.pedidoCatalogacion.set(r);this.lineaCatalogacion.set(null);},error:e=>this.fallo(e)});}
  abrirLineaP3(id:number):void{this.api.detalleLineaCatalogacion(id).subscribe({next:r=>{this.lineaCatalogacion.set(r);this.revisionIngreso.set(null);this.inventarioSeleccionadoP3.set(null);this.vinculoEditando.set(null);this.motivoCorreccionVinculo='';const vinculo=r.catalogacion?.vinculos?.[0];if(!vinculo){this.vinculoForm={producto_id:this.productoContextualP3()?.id_producto||0,observacion:''};this.cargarInventarioSeleccionP3(this.vinculoForm.producto_id);}if(this.correspondeIngresoP3(r)&&r.catalogacion?.estado==='confirmada'&&vinculo&&!vinculo.tiene_ingreso)this.revisarVinculo(vinculo);},error:e=>this.fallo(e)});}
  cargarInventarioSeleccionP3(productoId:number):void{this.inventarioSeleccionadoP3.set(null);if(!productoId)return;this.api.inventarioProducto(Number(productoId)).subscribe({next:r=>this.inventarioSeleccionadoP3.set(r as DetalleInventario),error:e=>this.fallo(e)});}
  saldoProyectadoP3(linea:DetalleAbastecimientoCatalogo):number|null{const inventario=this.inventarioSeleccionadoP3();const utilizable=Number(this.cantidadUtilizableP3(linea));if(!inventario?.apertura_confirmada||!Number.isFinite(utilizable))return null;return Number(inventario.saldo_base||0)+utilizable;}
  guardarVinculoP3():void{
    const l=this.lineaCatalogacion();
    if(!l)return;
    if(!this.correspondeIngresoP3(l))return this.mostrarError('No corresponde registrar una mercadería que no fue embarcada.');
    if(!this.vinculoForm.producto_id)return this.mostrarError('Selecciona el producto correspondiente.');
    const payload={producto_id:Number(this.vinculoForm.producto_id),observacion:this.vinculoForm.observacion.trim()};
    const editando=this.vinculoEditando();
    if(editando){
      if(!this.motivoCorreccionVinculo.trim())return this.mostrarError('Explica por qué se edita la identificación.');
      this.ejecutar(this.api.actualizarVinculo(editando.id_vinculo,{...payload,motivo:this.motivoCorreccionVinculo.trim()}),'La identificación del producto fue actualizada correctamente.',()=>this.finalizarRegistroP3());
      return;
    }
    this.ejecutar(this.api.agregarVinculo(l.id_linea,payload),'El producto fue identificado correctamente.',()=>this.finalizarRegistroP3());
  }
  editarVinculoP3(v:VinculoCatalogacion):void{this.vinculoEditando.set(v);this.motivoCorreccionVinculo='';this.vinculoForm={producto_id:v.producto_id,observacion:''};}
  cancelarEdicionVinculo():void{this.vinculoEditando.set(null);this.motivoCorreccionVinculo='';this.vinculoForm={producto_id:0,observacion:''};}
  revisarVinculo(v:VinculoCatalogacion):void{this.api.revisarIngreso(v.id_vinculo,this.justificacionIncidencias).subscribe({next:r=>{this.revisionIngreso.set(r);const base=this.productos().find(p=>p.id_producto===v.producto_id)?.presentacion_base;if(!base)return this.mostrarError('El producto no tiene una presentación base válida.');this.filasIngreso=[{presentacion_id:base.id_presentacion,cantidad:Number(r.cantidad_utilizable_base)}];},error:e=>this.fallo(e)});}
  confirmarIngresoP3(v:VinculoCatalogacion):void{
    const filas=this.filasIngreso.filter(f=>Number(f.cantidad)>0).map(f=>({presentacion_id:f.presentacion_id,cantidad:Number(f.cantidad)}));
    const cantidad=this.revisionIngreso()?.cantidad_utilizable_base??'indicada';
    this.pedirConfirmacion('Confirmar ingreso',`Se ingresarán ${cantidad} unidades utilizables al inventario. Esta operación se registrará una sola vez.`, 'Confirmar ingreso',()=>
      this.ejecutar(this.api.confirmarIngreso(v.id_vinculo,{filas,justificacion_incidencias:this.justificacionIncidencias,clave_idempotencia:crypto.randomUUID()}),'El ingreso al inventario fue registrado correctamente.',()=>{this.revisionIngreso.set(null);this.refrescarLineaP3();})
    );
  }
  totalAfectadasP3(linea:DetalleAbastecimientoCatalogo):string{return this.totalIncidenciasP3(linea,'piezas_afectadas');}
  totalRecuperadasP3(linea:DetalleAbastecimientoCatalogo):string{return this.totalIncidenciasP3(linea,'piezas_recuperadas');}
  cantidadUtilizableP3(linea:DetalleAbastecimientoCatalogo):string{const afectadas=this.totalIncidenciasNumeroP3(linea,'piezas_afectadas');const recuperadas=this.totalIncidenciasNumeroP3(linea,'piezas_recuperadas');if(afectadas===null||recuperadas===null)return 'Pendiente';return String(Number(linea.cantidad)-afectadas+recuperadas);}
  correspondeIngresoP3(linea:DetalleAbastecimientoCatalogo):boolean{return linea.estado_cumplimiento==='embarcada';}
  referenciaP3Inconsistente(linea:DetalleAbastecimientoCatalogo,v:VinculoCatalogacion):boolean{return Number(v.cantidad_referencia_base)!==Number(linea.cantidad);}
  private refrescarLineaP3():void{const id=this.lineaCatalogacion()?.id_linea;const p=this.pedidoCatalogacion()?.id_pedido;if(p)this.api.detallePedidoCatalogacion(p).subscribe({next:r=>this.pedidoCatalogacion.set(r),error:e=>this.fallo(e)});if(id)this.abrirLineaP3(id);}
  private finalizarRegistroP3():void{const pedidoId=this.pedidoCatalogacion()?.id_pedido;this.cancelarEdicionVinculo();this.lineaCatalogacion.set(null);this.revisionIngreso.set(null);this.inventarioSeleccionadoP3.set(null);this.buscarPedidos();if(pedidoId)this.api.detallePedidoCatalogacion(pedidoId,'por_catalogar').subscribe({next:r=>this.pedidoCatalogacion.set(r.detalles.length?r:null),error:e=>this.fallo(e)});}

  private totalIncidenciasP3(linea:DetalleAbastecimientoCatalogo,campo:'piezas_afectadas'|'piezas_recuperadas'):string{const total=this.totalIncidenciasNumeroP3(linea,campo);return total===null?'Pendiente':String(total);}
  private totalIncidenciasNumeroP3(linea:DetalleAbastecimientoCatalogo,campo:'piezas_afectadas'|'piezas_recuperadas'):number|null{const incidencias=linea.recepcion?.incidencias_linea||[];if(incidencias.some((inc:any)=>inc[campo]===null||inc[campo]===undefined))return null;return incidencias.reduce((total:number,inc:any)=>total+Number(inc[campo]),0);}

  abrirCodigo(p: PresentacionProducto): void {
    this.presentacionCodigo = p;
    this.codigoForm = { gtin_id: this.gtinsDisponibles()[0]?.id_gtin || 0 };
    this.panel.set('codigo');
  }
  guardarCodigo(): void {
    if (!this.presentacionCodigo) return;
    if (!this.presentacionCodigo.es_base) return this.generarInterno(this.presentacionCodigo);
    if (!this.codigoForm.gtin_id) return this.mostrarError('Primero registra o selecciona un EAN-13 disponible.');
    this.ejecutar(
      this.api.asignarEan13(this.presentacionCodigo.id_presentacion, Number(this.codigoForm.gtin_id)),
      'EAN-13 asignado.',
      () => this.despuesDeCodigo(),
    );
  }
  generarInterno(p: PresentacionProducto): void {
    this.ejecutar(this.api.generarCode128(p.id_presentacion), 'Código interno generado.', () => this.despuesDeCodigo());
  }
  abrirAsignacionDesdeItem(item: IdentificacionCatalogo): void {
    this.api.detalleProducto(item.producto_id).subscribe({
      next: producto => {
        this.detalle.set(producto);
        const presentacion = producto.presentaciones?.find(p => p.id_presentacion === item.presentacion_id);
        if (presentacion) this.abrirCodigo(presentacion);
      },
      error: e => this.fallo(e),
    });
  }
  abrirCorreccion(codigo: CodigoPresentacion): void {
    this.codigoCorrigiendo = codigo;
    this.correccionForm = { motivo: '', gtin_id: codigo.simbologia === 'ean13' ? (this.gtinsDisponibles()[0]?.id_gtin || 0) : 0 };
    this.panel.set('corregir-codigo');
  }
  guardarCorreccion(): void {
    if (!this.codigoCorrigiendo) return;
    if (this.codigoCorrigiendo.simbologia === 'ean13' && !this.correccionForm.gtin_id) return this.mostrarError('Selecciona un EAN-13 disponible.');
    this.ejecutar(this.api.corregirCodigo(this.codigoCorrigiendo.id_codigo, { motivo: this.correccionForm.motivo, gtin_id: this.correccionForm.gtin_id || null }), 'Código corregido; el anterior quedó retirado.', () => this.despuesDeCodigo());
  }
  escanear(): void {
    const valor = this.escaneoValor.trim();
    if (!valor) return;
    this.limpiarMensajes();
    this.api.escanear(valor).subscribe({
      next: codigo => {
        this.resultadoEscaneo.set(codigo);
        if (codigo.producto_id) this.api.detalleProducto(codigo.producto_id).subscribe({ next: producto => {
          this.detalle.set(producto);
          if (codigo.presentacion_id) this.presentacionSeleccionada.update(m => ({ ...m, [producto.id_producto]: codigo.presentacion_id! }));
        }});
      },
      error: e => { this.resultadoEscaneo.set(null); this.fallo(e); },
    });
  }
  descargarSvg(codigo: CodigoPresentacion): void {
    if (codigo.simbologia === 'code128') return this.emitir([{ codigo_id: codigo.id_codigo, copias: 1 }], 'descarga', 'svg');
    this.guardando.set(true); this.limpiarMensajes();
    this.api.vistaPreviaSvg(codigo.id_codigo).pipe(finalize(() => this.guardando.set(false))).subscribe({
      next: blob => { this.descargarArchivo(blob, `ean13-${codigo.valor}.svg`); this.mostrarResultado('Archivo descargado', 'La referencia EAN-13 fue descargada correctamente.'); },
      error: e => this.fallo(e),
    });
  }
  descargarPdf(codigo: CodigoPresentacion, impresion = false): void {
    if (codigo.simbologia !== 'code128') return this.mostrarError('Solo los códigos internos Code 128 se imprimen como etiquetas.');
    this.emitir([{ codigo_id: codigo.id_codigo, copias: 1 }], impresion ? 'impresion' : 'descarga', 'pdf');
  }
  emitirSeleccion(impresion = false): void {
    const items = this.identificaciones().filter(i => i.codigo && this.seleccionado(i.codigo.id_codigo)).map(i => ({ codigo_id: i.codigo!.id_codigo, copias: this.copiasCodigos()[i.codigo!.id_codigo] || 1 }));
    if (!items.length) return this.mostrarError('Selecciona al menos un código vigente.');
    this.emitir(items, impresion ? 'impresion' : 'descarga', 'pdf');
  }

  categoriaNombre(c: CategoriaCatalogo): string { return c.categoria_padre_nombre ? `${c.categoria_padre_nombre} / ${c.nombre}` : c.nombre; }
  subcategorias(principalId:number):CategoriaCatalogo[]{return this.categoriasActivas().filter(c=>c.categoria_padre_id===principalId);}
  cambiarPrincipalNueva(id:number):void{this.nuevoProducto.categoria_principal_id=Number(id);this.nuevoProducto.categoria_id=Number(id);}
  cambiarPrincipalEdicion(id:number):void{this.editarProductoForm.categoria_principal_id=Number(id);this.editarProductoForm.categoria_id=Number(id);}
  seleccionarFotoPrincipal(event:Event):void{const input=event.target as HTMLInputElement;const archivo=input.files?.[0];if(!archivo)return;if(!this.imagenValida(archivo)){input.value='';return;}if(this.fotoPrincipalPreview)URL.revokeObjectURL(this.fotoPrincipalPreview);this.fotoPrincipalArchivo=archivo;this.fotoPrincipalPreview=URL.createObjectURL(archivo);}
  seleccionarFotoEdicion(event:Event):void{const input=event.target as HTMLInputElement;const archivo=input.files?.[0];if(!archivo)return;if(!this.imagenValida(archivo)){input.value='';return;}this.limpiarFotoEdicion();this.fotoEdicionArchivo=archivo;this.fotoEdicionPreview=URL.createObjectURL(archivo);}
  quitarFotoEdicion():void{this.limpiarFotoEdicion();}
  seleccionarGaleria(event:Event):void{const input=event.target as HTMLInputElement;const disponibles=Math.max(0,8-this.fotosGaleriaArchivos.length);for(const archivo of Array.from(input.files||[]).slice(0,disponibles)){if(this.imagenValida(archivo)){this.fotosGaleriaArchivos.push(archivo);this.fotosGaleriaPreviews.push(URL.createObjectURL(archivo));}}input.value='';}
  quitarFotoPrincipal():void{if(this.fotoPrincipalPreview)URL.revokeObjectURL(this.fotoPrincipalPreview);this.fotoPrincipalArchivo=null;this.fotoPrincipalPreview='';}
  quitarFotoGaleria(indice:number):void{URL.revokeObjectURL(this.fotosGaleriaPreviews[indice]);this.fotosGaleriaArchivos.splice(indice,1);this.fotosGaleriaPreviews.splice(indice,1);}
  private imagenValida(archivo:File):boolean{if(!archivo.type.startsWith('image/')){this.mostrarError('Selecciona únicamente archivos de imagen.');return false;}if(archivo.size>5*1024*1024){this.mostrarError('Cada imagen debe pesar como máximo 5 MB.');return false;}return true;}
  private limpiarImagenesNuevaFicha():void{if(this.fotoPrincipalPreview)URL.revokeObjectURL(this.fotoPrincipalPreview);for(const preview of this.fotosGaleriaPreviews)URL.revokeObjectURL(preview);this.fotoPrincipalArchivo=null;this.fotoPrincipalPreview='';this.fotosGaleriaArchivos=[];this.fotosGaleriaPreviews=[];}
  private limpiarFotoEdicion():void{if(this.fotoEdicionPreview)URL.revokeObjectURL(this.fotoEdicionPreview);this.fotoEdicionArchivo=null;this.fotoEdicionPreview='';}
  equivalencia(p: PresentacionProducto): string { return p.es_base ? 'Unidad base' : `${p.cantidad_contenida} × ${p.presentacion_contenida_nombre} = ${p.equivalencia_base ?? '?'} base`; }

  tiposEmpaqueDisponibles(nombreActual = ''): string[] {
    const usados = new Set(
      (this.detalle()?.presentaciones || [])
        .filter(p => p.nombre.toLocaleLowerCase() !== nombreActual.toLocaleLowerCase())
        .map(p => p.nombre.toLocaleLowerCase())
    );
    return this.tiposEmpaque.filter(nombre => !usados.has(nombre.toLocaleLowerCase()));
  }

  presentacionesContenibles(tipoEmpaque: string, editando: PresentacionProducto | null = null): PresentacionProducto[] {
    const presentaciones = (this.detalle()?.presentaciones || []).filter(p => p.activa);
    const nivelContenedor = this.nivelesEmpaque[tipoEmpaque];
    if (!nivelContenedor) return [];
    return presentaciones.filter(p => {
      if (editando && (p.id_presentacion === editando.id_presentacion || this.cadenaIncluye(p, editando.id_presentacion, presentaciones))) return false;
      if (p.es_base) return true;
      const nivelContenido = this.nivelesEmpaque[p.nombre];
      return !!nivelContenido && nivelContenido < nivelContenedor;
    });
  }

  cambiarTipoNuevaPresentacion(): void {
    const permitidas = this.presentacionesContenibles(this.nuevaPresentacion.nombre);
    if (!permitidas.some(p => p.id_presentacion === Number(this.nuevaPresentacion.presentacion_contenida_id))) {
      this.nuevaPresentacion.presentacion_contenida_id = null;
    }
  }

  cambiarTipoPresentacionEditada(): void {
    if (!this.presentacionEditando) return;
    const permitidas = this.presentacionesContenibles(this.editarPresentacionForm.nombre, this.presentacionEditando);
    if (!permitidas.some(p => p.id_presentacion === Number(this.editarPresentacionForm.presentacion_contenida_id))) {
      this.editarPresentacionForm.presentacion_contenida_id = null;
    }
  }

  precioCalculado(contenidaId: number | null, cantidad: number): string | null {
    const contenida = this.detalle()?.presentaciones?.find(p => p.id_presentacion === Number(contenidaId));
    const precioBase = Number(this.detalle()?.presentacion_base?.precio_lista_bs);
    const factor = Number(cantidad);
    if (!contenida || !this.detalle()?.presentacion_base?.precio_lista_bs || !Number.isFinite(precioBase) || !Number.isFinite(factor) || factor < 2) return null;
    const equivalencia = factor * Number(contenida.equivalencia_base || 1);
    return (precioBase * equivalencia).toFixed(2);
  }

  equivalenciaPropuesta(contenidaId: number | null, cantidad: number, nombre: string): string | null {
    const contenida = this.detalle()?.presentaciones?.find(p => p.id_presentacion === Number(contenidaId));
    const factor = Number(cantidad);
    if (!nombre || !contenida || !Number.isFinite(factor) || factor < 2) return null;
    const totalBase = factor * Number(contenida.equivalencia_base || 1);
    const base = this.detalle()?.presentacion_base?.nombre || 'unidad base';
    return `1 ${nombre} = ${factor} ${contenida.nombre} = ${totalBase} ${base}`;
  }

  private cadenaIncluye(inicio: PresentacionProducto, buscadaId: number, presentaciones: PresentacionProducto[]): boolean {
    const mapa = new Map(presentaciones.map(p => [p.id_presentacion, p]));
    let actual: PresentacionProducto | undefined = inicio;
    const visitadas = new Set<number>();
    while (actual && !visitadas.has(actual.id_presentacion)) {
      if (actual.id_presentacion === buscadaId) return true;
      visitadas.add(actual.id_presentacion);
      actual = actual.presentacion_contenida_id ? mapa.get(actual.presentacion_contenida_id) : undefined;
    }
    return false;
  }

  private recargarYVer(producto: ProductoCatalogo): void { this.detalle.set(producto); this.cargar(); }
  private pedirConfirmacion(title:string,message:string,confirmText:string,accion:()=>void):void{
    this.accionPendiente=accion;
    this.procesandoDialogo.set(false);
    this.dialogo.set({title,message,type:'confirm',confirmText,cancelText:'Cancelar'});
  }
  private mostrarResultado(title:string,message:string,type:ActionDialogType='success'):void{
    this.accionPendiente=null;
    this.procesandoDialogo.set(false);
    this.dialogo.set({title,message,type,confirmText:'Aceptar',cancelText:'Cancelar'});
  }
  private mostrarError(message:string):void{
    this.error.set(message);
    this.mostrarResultado('No se pudo completar la acción',message,'error');
  }
  aceptarDialogo():void{
    if(this.dialogo()?.type==='confirm'&&this.accionPendiente){
      this.procesandoDialogo.set(true);
      this.accionPendiente();
      return;
    }
    this.cerrarDialogo();
  }
  cerrarDialogo():void{
    if(this.procesandoDialogo())return;
    this.dialogo.set(null);
    this.accionPendiente=null;
  }
  private ejecutar(obs: Observable<any>, mensaje: string, listo: (r: any) => void): void {
    this.guardando.set(true); this.limpiarMensajes();
    obs.pipe(finalize(() => this.guardando.set(false))).subscribe({ next: r => { listo(r); this.mostrarResultado('Operación completada',mensaje); }, error: e => this.fallo(e) });
  }
  private fallo(e: any): void { this.mostrarError(this.errorCampos(e?.error) || 'No se pudo completar la operación.'); }
  private errorCampos(error: any): string {
    if (typeof error === 'string') return error;
    if (Array.isArray(error)) return error.map(valor => this.errorCampos(valor)).find(Boolean) || '';
    if (!error || typeof error !== 'object') return '';
    if (typeof error.error === 'string') return error.error;
    for (const valor of Object.values(error)) {
      const mensaje = this.errorCampos(valor);
      if (mensaje) return mensaje;
    }
    return '';
  }
  private limpiarMensajes(): void { this.error.set(''); this.exito.set(''); }
  private etiquetas(texto: string): string[] { return texto.split(',').map(x => x.trim()).filter(Boolean); }
  private productoVacio() { return { nombre: '', categoria_principal_id: 0, categoria_id: 0, familia_predictiva_id: null as number | null, presentacion_base: 'Pieza', descripcion: '' }; }
  private presentacionVacia() { return { nombre: '', presentacion_contenida_id: null as number | null, cantidad_contenida: 2 }; }
  private despuesDeCodigo(): void {
    this.panel.set(null); this.presentacionCodigo = null; this.codigoCorrigiendo = null;
    this.cargar(); this.cargarCodigos(); this.cargarGtins();
    const actual = this.detalle();
    if (actual) this.api.detalleProducto(actual.id_producto).subscribe({ next: d => this.detalle.set(d) });
  }
  private emitir(items: { codigo_id: number; copias: number }[], accion: 'descarga' | 'impresion', formato: 'pdf' | 'svg'): void {
    this.guardando.set(true); this.limpiarMensajes();
    this.api.emitirEtiquetas({ items, accion, formato }).pipe(finalize(() => this.guardando.set(false))).subscribe({
      next: blob => {
        this.descargarArchivo(blob, formato === 'svg' ? 'codigo-interno-imporcon.svg' : (accion === 'impresion' ? 'etiquetas-internas-para-imprimir.pdf' : 'etiquetas-internas-imporcon.pdf'));
        this.mostrarResultado(accion === 'impresion' ? 'Documento preparado' : 'Archivo descargado', accion === 'impresion' ? 'El documento de impresión fue generado correctamente.' : 'El archivo fue descargado correctamente.');
        this.despuesDeCodigo();
      }, error: e => this.fallo(e),
    });
  }
  private descargarArchivo(blob: Blob, nombre: string): void {
    const url = URL.createObjectURL(blob);
    const enlace = document.createElement('a');
    enlace.href = url;
    enlace.download = nombre;
    enlace.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
}
