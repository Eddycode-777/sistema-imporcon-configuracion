import { CommonModule } from '@angular/common';
import { Component, computed, effect, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { finalize, forkJoin, Observable } from 'rxjs';
import { AgenteCompra, Pedido, Proveedor } from '../../../../core/models/supply.models';
import { SupplyService } from '../../../../core/services/supply.service';
import { ActionDialogComponent } from '../../../../shared/components/action-dialog/action-dialog.component';

@Component({
  selector: 'app-supply', standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, ActionDialogComponent],
  templateUrl: './supply.component.html', styleUrls: ['./supply.component.scss', './supply.component.overrides.scss'],
})
export class SupplyComponent implements OnInit {
  private readonly api = inject(SupplyService);
  readonly pedidos = signal<Pedido[]>([]);
  readonly agentes = signal<AgenteCompra[]>([]);
  readonly proveedores = signal<Proveedor[]>([]);
  readonly cargando = signal(true);
  readonly guardando = signal(false);
  readonly error = signal('');
  readonly exito = signal('');
  readonly dialogo = signal<{titulo:string;mensaje:string;tipo:'success'|'error'}|null>(null);
  private readonly ocultarMensajeExito = effect((onCleanup) => {
    if (!this.exito()) return;
    const temporizador = window.setTimeout(() => this.exito.set(''), 4000);
    onCleanup(() => window.clearTimeout(temporizador));
  });
  readonly seccion = signal<'pedidos' | 'agentes' | 'proveedores'>('pedidos');
  readonly filtro = signal('');
  readonly estado = signal('');
  readonly fechaDesde = signal('');
  readonly fechaHasta = signal('');
  readonly paginaActual = signal(1);
  readonly busquedaAgentes = signal('');
  readonly paginaAgentes = signal(1);
  readonly busquedaProveedores = signal('');
  readonly paginaProveedores = signal(1);
  readonly tamanoPagina = 10;
  mostrarFormulario = false;
  nuevoPedido = { agente_compra_id: 0, nota_destino: '' };
  nuevoAgente = { nombre: '', empresa: '', telefono_wechat: '', email: '' };
  nuevoProveedor = { codigo_tienda: '', nombre: '', telefono: '', linea_producto: '', agente_compra_id: null as number | null };

  readonly pedidosFiltrados = computed(() => {
    const q = this.filtro().trim().toLowerCase();
    const desde = this.fechaDesde();
    const hasta = this.fechaHasta();
    return [...this.pedidos()]
      .filter(p => {
        const fecha = p.fecha_creacion?.slice(0, 10) || '';
        return (!this.estado() || p.estado === this.estado())
          && (!q || `${p.nota_destino ?? ''} ${this.nombreAgente(p.agente_compra_id)}`.toLowerCase().includes(q))
          && (!desde || (fecha && fecha >= desde))
          && (!hasta || (fecha && fecha <= hasta));
      })
      .sort((a, b) => (b.fecha_creacion || '').localeCompare(a.fecha_creacion || ''));
  });
  readonly enPreparacion = computed(() => this.pedidos().filter(p => p.estado === 'en_preparacion').length);
  readonly enGestion = computed(() => this.pedidos().filter(p => p.estado === 'en_gestion_con_agente').length);
  readonly confirmados = computed(() => this.pedidos().filter(p => p.estado === 'confirmado').length);
  readonly totalPaginas = computed(() => Math.max(1, Math.ceil(this.pedidosFiltrados().length / this.tamanoPagina)));
  readonly pedidosPagina = computed(() => {
    const pagina = Math.min(this.paginaActual(), this.totalPaginas());
    const inicio = (pagina - 1) * this.tamanoPagina;
    return this.pedidosFiltrados().slice(inicio, inicio + this.tamanoPagina);
  });
  readonly agentesFiltrados = computed(() => {
    const q = this.busquedaAgentes().trim().toLowerCase();
    return [...this.agentes()]
      .filter(a => !q || `${a.nombre} ${a.empresa ?? ''} ${a.telefono_wechat ?? ''} ${a.email ?? ''}`.toLowerCase().includes(q))
      .sort((a, b) => a.nombre.localeCompare(b.nombre));
  });
  readonly totalPaginasAgentes = computed(() => Math.max(1, Math.ceil(this.agentesFiltrados().length / this.tamanoPagina)));
  readonly agentesPagina = computed(() => {
    const pagina = Math.min(this.paginaAgentes(), this.totalPaginasAgentes());
    const inicio = (pagina - 1) * this.tamanoPagina;
    return this.agentesFiltrados().slice(inicio, inicio + this.tamanoPagina);
  });
  readonly proveedoresFiltrados = computed(() => {
    const q = this.busquedaProveedores().trim().toLowerCase();
    return [...this.proveedores()]
      .filter(p => !q || `${p.codigo_tienda} ${p.nombre ?? ''} ${p.linea_producto ?? ''} ${this.nombreAgente(p.agente_compra_id)}`.toLowerCase().includes(q))
      .sort((a, b) => a.codigo_tienda.localeCompare(b.codigo_tienda));
  });
  readonly totalPaginasProveedores = computed(() => Math.max(1, Math.ceil(this.proveedoresFiltrados().length / this.tamanoPagina)));
  readonly proveedoresPagina = computed(() => {
    const pagina = Math.min(this.paginaProveedores(), this.totalPaginasProveedores());
    const inicio = (pagina - 1) * this.tamanoPagina;
    return this.proveedoresFiltrados().slice(inicio, inicio + this.tamanoPagina);
  });

  ngOnInit(): void { this.cargar(); }
  cargar(): void {
    this.cargando.set(true); this.error.set('');
    forkJoin({ pedidos: this.api.listarPedidos(), agentes: this.api.listarAgentes(), proveedores: this.api.listarProveedores() })
      .pipe(finalize(() => this.cargando.set(false)))
      .subscribe({ next: r => { this.pedidos.set(r.pedidos.pedidos); this.agentes.set(r.agentes.agentes); this.proveedores.set(r.proveedores.proveedores); }, error: e => this.mostrarError(e) });
  }
  seleccionar(seccion: 'pedidos' | 'agentes' | 'proveedores'): void { this.seccion.set(seccion); this.mostrarFormulario = false; this.limpiarMensajes(); }
  crearPedido(): void {
    if (!this.nuevoPedido.agente_compra_id) return this.error.set('Selecciona un agente de compra.');
    this.ejecutar(this.api.crearPedido(this.nuevoPedido), 'El pedido fue creado correctamente.', () => { this.nuevoPedido = { agente_compra_id: 0, nota_destino: '' }; this.cargar(); });
  }
  crearAgente(): void {
    if (!this.nuevoAgente.nombre.trim()) return this.error.set('Escribe el nombre del agente.');
    this.ejecutar(this.api.crearAgente(this.nuevoAgente), 'El agente de compra fue registrado correctamente.', () => { this.nuevoAgente = { nombre: '', empresa: '', telefono_wechat: '', email: '' }; this.cargar(); });
  }
  crearProveedor(): void {
    if (!this.nuevoProveedor.codigo_tienda.trim()) return this.error.set('Escribe el código de tienda.');
    this.ejecutar(this.api.crearProveedor(this.nuevoProveedor), 'El proveedor fue registrado correctamente.', () => { this.nuevoProveedor = { codigo_tienda: '', nombre: '', telefono: '', linea_producto: '', agente_compra_id: null }; this.cargar(); });
  }
  nombreAgente(id: number | null | undefined): string { return this.agentes().find(a => a.id_agente === id)?.nombre ?? 'Sin asignar'; }
  etiquetaEstado(estado: string): string { return ({ en_preparacion: 'Planificando', en_gestion_con_agente: 'En Gestión', confirmado: 'Confirmado', cancelado: 'Cancelado' } as Record<string, string>)[estado] ?? estado; }
  actualizarBusqueda(event: Event): void { this.filtro.set((event.target as HTMLInputElement).value); this.paginaActual.set(1); }
  actualizarEstado(event: Event): void { this.estado.set((event.target as HTMLSelectElement).value); this.paginaActual.set(1); }
  actualizarFecha(tipo: 'desde' | 'hasta', event: Event): void { this[tipo === 'desde' ? 'fechaDesde' : 'fechaHasta'].set((event.target as HTMLInputElement).value); this.paginaActual.set(1); }
  limpiarFiltros(): void { this.filtro.set(''); this.estado.set(''); this.fechaDesde.set(''); this.fechaHasta.set(''); this.paginaActual.set(1); }
  irPagina(pagina: number): void { if (pagina >= 1 && pagina <= this.totalPaginas()) this.paginaActual.set(pagina); }
  primerRegistroPagina(): number { return this.pedidosFiltrados().length ? (this.paginaActual() - 1) * this.tamanoPagina + 1 : 0; }
  ultimoRegistroPagina(): number { return Math.min(this.paginaActual() * this.tamanoPagina, this.pedidosFiltrados().length); }
  actualizarBusquedaAgentes(event: Event): void { this.busquedaAgentes.set((event.target as HTMLInputElement).value); this.paginaAgentes.set(1); }
  irPaginaAgentes(pagina: number): void { if (pagina >= 1 && pagina <= this.totalPaginasAgentes()) this.paginaAgentes.set(pagina); }
  primerAgentePagina(): number { return this.agentesFiltrados().length ? (this.paginaAgentes() - 1) * this.tamanoPagina + 1 : 0; }
  ultimoAgentePagina(): number { return Math.min(this.paginaAgentes() * this.tamanoPagina, this.agentesFiltrados().length); }
  actualizarBusquedaProveedores(event: Event): void { this.busquedaProveedores.set((event.target as HTMLInputElement).value); this.paginaProveedores.set(1); }
  irPaginaProveedores(pagina: number): void { if (pagina >= 1 && pagina <= this.totalPaginasProveedores()) this.paginaProveedores.set(pagina); }
  primerProveedorPagina(): number { return this.proveedoresFiltrados().length ? (this.paginaProveedores() - 1) * this.tamanoPagina + 1 : 0; }
  ultimoProveedorPagina(): number { return Math.min(this.paginaProveedores() * this.tamanoPagina, this.proveedoresFiltrados().length); }
  private ejecutar(obs: Observable<unknown>, mensaje: string, listo: () => void): void {
    this.guardando.set(true); this.limpiarMensajes();
    obs.pipe(finalize(() => this.guardando.set(false))).subscribe({ next: () => { this.mostrarFormulario = false; listo(); this.dialogo.set({titulo:'Operación completada',mensaje,tipo:'success'}); }, error: (e: any) => this.mostrarError(e) });
  }
  private limpiarMensajes(): void { this.error.set(''); this.exito.set(''); }
  private mostrarError(e: any): void {
    const mensaje=e?.error?.error||e?.error?.detail||'No se pudo completar la operación. Intenta nuevamente.';
    this.error.set(mensaje);
    this.dialogo.set({titulo:'No se pudo completar la acción',mensaje,tipo:'error'});
  }
}
