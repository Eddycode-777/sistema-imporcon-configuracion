import { CommonModule } from '@angular/common';
import { AfterViewInit, Component, computed, DestroyRef, ElementRef, inject, OnInit, signal, ViewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { catchError, EMPTY, filter, finalize, forkJoin, interval, switchMap } from 'rxjs';
import {
  EventoPreparacion,
  IncidenciaPreparacion,
  OpcionesPedidos,
  PaginaPedidos,
  PedidoVenta,
  ResumenProductoPreparacion,
} from '../../../../../core/models/sales.models';
import { SalesService } from '../../../../../core/services/sales.service';
import { TokenService } from '../../../../../core/services/token.service';
import { SalesDialogHostComponent } from '../shared/sales-dialog-host.component';
import { SalesDialogService } from '../shared/sales-dialog.service';

type GrupoHistorial = {
  productoId: number;
  productoNombre: string;
  fotoUrl: string;
  totalNeto: number;
  eventos: EventoPreparacion[];
};

type ResumenLectura = {
  clave: string;
  presentacion: string;
  tipo: EventoPreparacion['tipo'];
  delta: number;
  cantidad: number;
};

@Component({
  selector: 'app-preparation',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, SalesDialogHostComponent],
  templateUrl: './preparation.component.html',
  styleUrl: './preparation.component.scss',
})
export class PreparationComponent implements OnInit, AfterViewInit {
  private readonly service = inject(SalesService);
  private readonly route = inject(ActivatedRoute);
  private readonly token = inject(TokenService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly dialogs = inject(SalesDialogService);

  @ViewChild('scanner') scanner?: ElementRef<HTMLInputElement>;

  readonly bandeja = signal<PaginaPedidos | null>(null);
  readonly pedido = signal<PedidoVenta | null>(null);
  readonly opciones = signal<OpcionesPedidos | null>(null);
  readonly cargando = signal(true);
  readonly procesando = signal(false);
  readonly feedback = signal<{ tipo: 'ok' | 'error'; texto: string } | null>(null);
  readonly modalConteo = signal(false);
  readonly modalReportarFaltante = signal(false);
  readonly modalResolver = signal(false);
  readonly modalHistorial = signal(false);
  readonly productoDetalle = signal<ResumenProductoPreparacion | null>(null);
  readonly usuario = this.token.usuarioActual;

  readonly productosOrdenados = computed(() =>
    [...(this.pedido()?.resumen_productos || [])].sort(
      (a, b) => Number(a.pendiente_base === 0) - Number(b.pendiente_base === 0),
    ),
  );

  readonly ultimoEvento = computed(() => this.eventosOrdenados()[0] || null);

  readonly ultimaLecturaReversible = computed(() =>
    this.eventosOrdenados().find((evento) => evento.delta_cantidad_base > 0 && !evento.tiene_reversion) || null,
  );

  readonly historialGrupos = computed<GrupoHistorial[]>(() => {
    const pedido = this.pedido();
    const grupos = new Map<number, GrupoHistorial>();
    for (const evento of this.eventosOrdenados()) {
      const producto = pedido?.resumen_productos?.find((item) => item.producto_id === evento.producto_id);
      const grupo = grupos.get(evento.producto_id) || {
        productoId: evento.producto_id,
        productoNombre: producto?.producto_nombre || `Producto #${evento.producto_id}`,
        fotoUrl: producto?.foto_url || '',
        totalNeto: 0,
        eventos: [],
      };
      grupo.totalNeto += evento.delta_cantidad_base;
      grupo.eventos.push(evento);
      grupos.set(evento.producto_id, grupo);
    }
    return [...grupos.values()];
  });

  id: number | null = null;
  codigo = '';
  conteoProducto: number | null = null;
  conteoPresentacion: number | null = null;
  conteoCantidad = 1;
  productoFaltante: ResumenProductoPreparacion | null = null;
  cantidadFaltante: number | null = null;
  descripcionFaltante = '';
  incidenciaResolver: IncidenciaPreparacion | null = null;
  resolverDetalle: number | null = null;
  resolverNuevaCantidad: number | null = null;
  resolverTexto = '';

  ngOnInit() {
    const raw = this.route.snapshot.paramMap.get('id');
    this.id = raw ? Number(raw) : null;
    if (this.id) {
      this.cargarDetalle();
      this.iniciarActualizacionAutomatica();
    }
    else this.cargarBandeja();
  }

  ngAfterViewInit() {
    this.enfocar();
  }

  cargarBandeja() {
    this.cargando.set(true);
    this.service
      .bandeja()
      .pipe(finalize(() => this.cargando.set(false)))
      .subscribe({ next: (r) => this.bandeja.set(r), error: (e) => this.fallo(e) });
  }

  cargarDetalle() {
    this.cargando.set(true);
    forkJoin({ pedido: this.service.detalle(this.id!), opciones: this.service.opciones() })
      .pipe(
        finalize(() => {
          this.cargando.set(false);
          this.enfocar();
        }),
      )
      .subscribe({
        next: (r) => {
          this.pedido.set(r.pedido);
          this.opciones.set(r.opciones);
        },
        error: (e) => this.fallo(e),
      });
  }

  escanear() {
    const valor = this.codigo.trim();
    if (!valor || !this.id) return;
    this.codigo = '';
    this.procesando.set(true);
    this.service
      .escanear(this.id, valor, crypto.randomUUID())
      .pipe(
        finalize(() => {
          this.procesando.set(false);
          this.enfocar();
        }),
      )
      .subscribe({
        next: (p) => {
          this.pedido.set(p);
          this.feedback.set({ tipo: 'ok', texto: `Código ${valor} aceptado.` });
        },
        error: (e) => this.fallo(e),
      });
  }

  presentacionesConteo() {
    return this.opciones()?.productos.find((p) => p.id_producto === this.conteoProducto)?.presentaciones || [];
  }

  tieneCodigoVigente(productoId: number) {
    return !!this.opciones()
      ?.productos.find((producto) => producto.id_producto === productoId)
      ?.presentaciones.some((presentacion) => !!presentacion.codigo?.trim());
  }

  registrarConteo() {
    if (!this.id || !this.conteoProducto || !this.conteoPresentacion || this.conteoCantidad < 1 || this.conteoBloqueado()) return;
    this.procesando.set(true);
    this.service
      .contar(this.id, this.conteoProducto, this.conteoPresentacion, this.conteoCantidad, crypto.randomUUID())
      .pipe(
        finalize(() => {
          this.procesando.set(false);
          this.enfocar();
        }),
      )
      .subscribe({
        next: (p) => {
          this.pedido.set(p);
          this.modalConteo.set(false);
          this.feedback.set({ tipo: 'ok', texto: 'Conteo registrado correctamente.' });
        },
        error: (e) => this.fallo(e),
      });
  }

  abrirDetalle(producto: ResumenProductoPreparacion) {
    this.productoDetalle.set(producto);
  }

  tieneFaltanteAbierto(productoId: number) {
    return !!this.pedido()?.incidencias?.some(
      (incidencia) => incidencia.producto_id === productoId && incidencia.estado === 'abierta',
    );
  }

  abrirReportarFaltante(producto: ResumenProductoPreparacion) {
    if (producto.pendiente_base < 1 || this.tieneFaltanteAbierto(producto.producto_id)) return;
    this.productoFaltante = producto;
    this.cantidadFaltante = producto.pendiente_base;
    this.descripcionFaltante = '';
    this.modalReportarFaltante.set(true);
  }

  reportarFaltante() {
    const producto = this.productoFaltante;
    const cantidad = this.cantidadFaltante;
    const descripcion = this.descripcionFaltante.trim();
    if (
      !this.id
      || !producto
      || cantidad === null
      || !Number.isInteger(cantidad)
      || cantidad < 1
      || cantidad > producto.pendiente_base
      || descripcion.length < 3
    ) {
      this.dialogs.error(
        null,
        'Ingrese una cantidad entera entre 1 y la cantidad pendiente, y explique el faltante.',
      );
      return;
    }
    const pedidoId = this.id;
    this.dialogs.confirm({
      title: 'Reportar faltante',
      message: `Se registrarán ${cantidad} unidades base faltantes de ${producto.producto_nombre}.`,
      confirmText: 'Confirmar reporte',
      request: () => {
        this.procesando.set(true);
        return this.service
          .reportarFaltante(pedidoId, producto.producto_id, cantidad, descripcion)
          .pipe(
            switchMap(() => this.service.detalle(pedidoId)),
            finalize(() => this.procesando.set(false)),
          );
      },
      successMessage: 'El faltante fue reportado correctamente.',
      onSuccess: (pedido) => {
        this.pedido.set(pedido);
        this.modalReportarFaltante.set(false);
        this.productoFaltante = null;
        this.enfocar();
      },
      errorMessage: 'No fue posible reportar el faltante.',
    });
  }

  tomarProducto(productoId: number) {
    if (!this.id) return;
    this.procesando.set(true);
    this.service.tomarProducto(this.id, productoId)
      .pipe(finalize(() => this.procesando.set(false)))
      .subscribe({
        next: (pedido) => {
          this.pedido.set(pedido);
          this.feedback.set({ tipo: 'ok', texto: 'Producto asignado. Ya puedes escanear o registrar el conteo.' });
          this.enfocar();
        },
        error: (e) => this.fallo(e),
      });
  }

  liberarProducto(productoId: number) {
    if (!this.id) return;
    const pedidoId = this.id;
    this.dialogs.confirm({
      title: 'Liberar producto',
      message: 'El producto quedará disponible para que otro preparador pueda continuarlo. ¿Deseas liberarlo?',
      confirmText: 'Liberar producto',
      request: () => {
        this.procesando.set(true);
        return this.service.liberarProducto(pedidoId, productoId).pipe(finalize(() => this.procesando.set(false)));
      },
      successMessage: 'El producto quedó disponible para los demás preparadores.',
      onSuccess: pedido => this.pedido.set(pedido),
      errorMessage: 'No fue posible liberar el producto.',
    });
  }

  asignadoAMi(producto: ResumenProductoPreparacion) {
    return producto.preparador_actual?.usuario_id === this.usuario()?.id_usuario;
  }

  bloqueadoPorOtro(producto: ResumenProductoPreparacion | undefined) {
    return !!producto?.preparador_actual && !this.asignadoAMi(producto);
  }

  conteoBloqueado() {
    const producto = this.pedido()?.resumen_productos?.find((item) => item.producto_id === this.conteoProducto);
    return this.bloqueadoPorOtro(producto);
  }

  lineasProductoDetalle() {
    const productoId = this.productoDetalle()?.producto_id;
    return this.pedido()?.detalles.filter((detalle) => detalle.producto_id === productoId) || [];
  }

  resumenLecturas(eventos: EventoPreparacion[]): ResumenLectura[] {
    const resumen = new Map<string, ResumenLectura>();
    for (const evento of [...eventos].reverse()) {
      const clave = `${evento.presentacion_id}|${evento.tipo}|${evento.delta_cantidad_base}`;
      const existente = resumen.get(clave);
      if (existente) existente.cantidad += 1;
      else {
        resumen.set(clave, {
          clave,
          presentacion: evento.presentacion_nombre,
          tipo: evento.tipo,
          delta: evento.delta_cantidad_base,
          cantidad: 1,
        });
      }
    }
    return [...resumen.values()];
  }

  abrirResolver(i: IncidenciaPreparacion) {
    this.incidenciaResolver = i;
    this.resolverDetalle = null;
    this.resolverNuevaCantidad = null;
    this.resolverTexto = '';
    this.modalResolver.set(true);
  }

  detallesIncidencia() {
    return this.pedido()?.detalles.filter((d) => d.producto_id === this.incidenciaResolver?.producto_id) || [];
  }

  resolver() {
    if (!this.incidenciaResolver || this.resolverTexto.trim().length < 3) {
      this.dialogs.error(null, 'Explique cómo se resolvió el faltante antes de continuar.');
      return;
    }
    const incidenciaId = this.incidenciaResolver.id_incidencia;
    this.dialogs.confirm({
      title: 'Resolver faltante',
      message: this.resolverDetalle
        ? 'Se registrará la resolución y se ajustará la cantidad de la línea seleccionada.'
        : 'Se registrará la resolución sin modificar las cantidades del pedido.',
      confirmText: 'Confirmar resolución',
      request: () => {
        this.procesando.set(true);
        return this.service.resolverFaltante(
          incidenciaId,
          this.resolverDetalle,
          this.resolverDetalle ? this.resolverNuevaCantidad : null,
          this.resolverTexto,
        ).pipe(finalize(() => this.procesando.set(false)));
      },
      successMessage: 'El faltante fue resuelto correctamente.',
      onSuccess: pedido => { this.pedido.set(pedido); this.modalResolver.set(false); this.enfocar(); },
      errorMessage: 'No fue posible resolver el faltante.',
    });
  }

  deshacerUltimaLectura() {
    const evento = this.ultimaLecturaReversible();
    if (evento) this.revertir(evento.id_evento);
  }

  revertir(eventoId: number) {
    if (!this.id) return;
    const pedidoId = this.id;
    this.dialogs.confirm({
      title: 'Revertir lectura',
      message: 'La lectura se revertirá sin borrar su registro del historial.',
      confirmText: 'Revertir lectura',
      inputLabel: 'Motivo de la reversión',
      inputPlaceholder: 'Explique por qué necesita revertirla',
      inputRequired: true,
      request: motivo => {
        this.procesando.set(true);
        return this.service.revertir(pedidoId, eventoId, motivo, crypto.randomUUID()).pipe(finalize(() => this.procesando.set(false)));
      },
      successMessage: 'La lectura fue revertida correctamente y se conservó su historial.',
      onSuccess: pedido => { this.pedido.set(pedido); this.enfocar(); },
      errorMessage: 'No fue posible revertir la lectura.',
    });
  }

  finalizar() {
    if (!this.id) return;
    const pedidoId = this.id;
    this.dialogs.confirm({
      title: 'Finalizar preparación',
      message: 'Confirma que todas las cantidades están completas y verificadas. Después el pedido quedará marcado como preparado.',
      confirmText: 'Marcar preparado',
      request: () => {
        this.procesando.set(true);
        return this.service.finalizar(pedidoId).pipe(finalize(() => this.procesando.set(false)));
      },
      successMessage: 'El pedido fue marcado como preparado correctamente.',
      onSuccess: pedido => this.pedido.set(pedido),
      errorMessage: 'No fue posible finalizar la preparación.',
    });
  }

  puedeFinalizar() {
    const p = this.pedido();
    return !!p && p.resumen_productos?.every((x) => x.pendiente_base === 0) && !p.incidencias?.some((i) => i.estado === 'abierta');
  }

  etiquetaEstado(e: string) {
    return (
      {
        pendiente_preparacion: 'Pendiente',
        en_preparacion: 'En preparación',
        preparado: 'Preparado',
      } as Record<string, string>
    )[e] || e;
  }

  private eventosOrdenados() {
    return [...(this.pedido()?.eventos || [])].sort((a, b) => b.id_evento - a.id_evento);
  }

  private iniciarActualizacionAutomatica() {
    interval(4000).pipe(
      filter(() => !!this.id && !this.cargando() && !this.procesando()),
      switchMap(() => this.service.detalle(this.id!).pipe(catchError(() => EMPTY))),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe((pedido) => this.pedido.set(pedido));
  }

  private enfocar() {
    setTimeout(() => this.scanner?.nativeElement.focus(), 50);
  }

  private fallo(e: any) {
    this.feedback.set({ tipo: 'error', texto: e?.error?.error || 'No fue posible completar la operación.' });
    this.enfocar();
  }
}
