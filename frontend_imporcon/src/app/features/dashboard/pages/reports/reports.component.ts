import { CommonModule } from '@angular/common';
import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { finalize, Observable } from 'rxjs';

import {
  ExistenciaReporte,
  FiltrosReporte,
  FormatoReporte,
  ReporteAbastecimientoRespuesta,
  ReporteCobranzaRespuesta,
  ReporteInventarioRespuesta,
  ReporteVentasRespuesta,
  TipoReporte,
  VistaInventario,
} from '../../../../core/models/report.models';
import { ReportService } from '../../../../core/services/report.service';

interface OpcionReporte {
  id: TipoReporte;
  etiqueta: string;
  icono: string;
}

@Component({
  selector: 'app-reports',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './reports.component.html',
  styleUrl: './reports.component.scss',
})
export class ReportsComponent implements OnInit {
  private readonly api = inject(ReportService);
  private readonly destroyRef = inject(DestroyRef);

  readonly opciones: OpcionReporte[] = [
    { id: 'ventas', etiqueta: 'Ventas', icono: 'bx-receipt' },
    { id: 'inventario', etiqueta: 'Inventario', icono: 'bx-package' },
    { id: 'cuentas_por_cobrar', etiqueta: 'Cuentas por cobrar', icono: 'bx-wallet' },
    { id: 'abastecimiento', etiqueta: 'Abastecimiento', icono: 'bx-world' },
  ];

  readonly activo = signal<TipoReporte>('ventas');
  readonly pagina = signal(1);
  readonly cargando = signal(false);
  readonly exportando = signal<FormatoReporte | null>(null);
  readonly error = signal('');
  readonly ventas = signal<ReporteVentasRespuesta | null>(null);
  readonly inventario = signal<ReporteInventarioRespuesta | null>(null);
  readonly cobranza = signal<ReporteCobranzaRespuesta | null>(null);
  readonly abastecimiento = signal<ReporteAbastecimientoRespuesta | null>(null);

  fechaDesde = '';
  fechaHasta = '';
  busqueda = '';
  condicionPago = '';
  vistaInventario: VistaInventario = 'existencias';
  estadoStock = 'todos';
  tipoMovimiento = '';
  direccion = '';
  estadoCobranza = 'todos';
  estadoPedido = '';

  ngOnInit(): void {
    const hoy = new Date();
    this.fechaHasta = this.fechaLocal(hoy);
    this.fechaDesde = this.fechaLocal(new Date(hoy.getFullYear(), hoy.getMonth(), 1));
    this.cargar();
  }

  seleccionar(tipo: TipoReporte): void {
    if (this.activo() === tipo) return;
    this.activo.set(tipo);
    this.busqueda = '';
    this.pagina.set(1);
    this.error.set('');
    this.cargar();
  }

  buscar(): void {
    this.pagina.set(1);
    this.cargar();
  }

  cambiarVistaInventario(): void {
    this.pagina.set(1);
    this.cargar();
  }

  limpiar(): void {
    this.busqueda = '';
    this.condicionPago = '';
    this.estadoStock = 'todos';
    this.tipoMovimiento = '';
    this.direccion = '';
    this.estadoCobranza = 'todos';
    this.estadoPedido = '';
    this.buscar();
  }

  cargar(): void {
    this.cargando.set(true);
    this.error.set('');
    const tipo = this.activo();
    this.solicitud(tipo, this.filtros(true)).pipe(
      finalize(() => this.cargando.set(false)),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe({
      next: (respuesta) => {
        if (tipo === 'ventas') this.ventas.set(respuesta as ReporteVentasRespuesta);
        if (tipo === 'inventario') this.inventario.set(respuesta as ReporteInventarioRespuesta);
        if (tipo === 'cuentas_por_cobrar') this.cobranza.set(respuesta as ReporteCobranzaRespuesta);
        if (tipo === 'abastecimiento') this.abastecimiento.set(respuesta as ReporteAbastecimientoRespuesta);
      },
      error: (e) => this.error.set(this.mensajeError(e)),
    });
  }

  irPagina(nuevaPagina: number): void {
    const total = this.totalPaginas();
    if (nuevaPagina < 1 || nuevaPagina > total || nuevaPagina === this.pagina()) return;
    this.pagina.set(nuevaPagina);
    this.cargar();
  }

  totalPaginas(): number {
    return this.respuestaActual()?.paginacion.total_paginas ?? 1;
  }

  totalRegistros(): number {
    return this.respuestaActual()?.paginacion.total ?? 0;
  }

  exportar(formato: FormatoReporte): void {
    if (this.exportando()) return;
    const tipo = this.activo();
    this.exportando.set(formato);
    this.error.set('');
    this.api.exportar(tipo, formato, this.filtros(false)).pipe(
      finalize(() => this.exportando.set(null)),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe({
      next: (archivo) => this.descargar(archivo, `${this.nombreArchivo(tipo)}.${formato === 'pdf' ? 'pdf' : 'xlsx'}`),
      error: (e) => this.error.set(this.mensajeError(e, 'No fue posible generar el archivo. Inténtalo nuevamente.')),
    });
  }

  imprimir(): void {
    window.print();
  }

  etiquetaEstado(valor: string | null): string {
    if (!valor) return 'Sin registrar';
    const etiquetas: Record<string, string> = {
      contado: 'Contado', credito: 'Crédito', normal: 'Normal', bajo_minimo: 'Bajo mínimo',
      agotado: 'Agotado', sin_apertura: 'Sin apertura', entrada: 'Entrada', salida: 'Salida',
      vigente: 'Vigente', vencida: 'Vencida', en_preparacion: 'En planificación',
      en_gestion_con_agente: 'En gestión', confirmado: 'Confirmado', cancelado: 'Cancelado',
      finalizada: 'Finalizada', en_proceso: 'En proceso', pendiente: 'Pendiente',
      apertura: 'Stock inicial', ingreso_recepcion: 'Ingreso por recepción', salida_venta: 'Salida por venta',
      perdida: 'Pérdida o daño', recuperacion: 'Recuperación', correccion: 'Corrección',
      anulacion: 'Anulación', conciliacion_recepcion: 'Conciliación', ajuste_entrada: 'Aumento manual',
    };
    return etiquetas[valor] ?? valor.replaceAll('_', ' ');
  }

  claseEstado(valor: string | null): string {
    if (!valor) return 'neutral';
    if (['normal', 'vigente', 'confirmado', 'finalizada', 'entrada'].includes(valor)) return 'positivo';
    if (['agotado', 'vencida', 'cancelado', 'salida'].includes(valor)) return 'critico';
    if (['bajo_minimo', 'pendiente', 'en_preparacion', 'en_gestion_con_agente'].includes(valor)) return 'alerta';
    return 'neutral';
  }

  ubicacionesTexto(ubicaciones: ExistenciaReporte['ubicaciones']): string {
    const referencias = ubicaciones
      .map((ubicacion) => typeof ubicacion === 'string'
        ? ubicacion
        : ubicacion.referencia || ubicacion.nombre)
      .filter((referencia) => referencia.trim().length > 0);
    return referencias.join(' · ') || 'Sin asignar';
  }

  private solicitud(tipo: TipoReporte, filtros: FiltrosReporte): Observable<unknown> {
    if (tipo === 'ventas') return this.api.ventas(filtros);
    if (tipo === 'inventario') return this.api.inventario(filtros);
    if (tipo === 'cuentas_por_cobrar') return this.api.cuentasPorCobrar(filtros);
    return this.api.abastecimiento(filtros);
  }

  private filtros(incluirPaginacion: boolean): FiltrosReporte {
    const base: FiltrosReporte = {
      q: this.busqueda.trim(),
      pagina: incluirPaginacion ? this.pagina() : undefined,
      tamano: incluirPaginacion ? 12 : undefined,
    };
    if (this.activo() !== 'cuentas_por_cobrar' && (this.activo() !== 'inventario' || this.vistaInventario === 'movimientos')) {
      base['fecha_desde'] = this.fechaDesde;
      base['fecha_hasta'] = this.fechaHasta;
    }
    if (this.activo() === 'ventas') base['condicion_pago'] = this.condicionPago;
    if (this.activo() === 'inventario') {
      base['vista'] = this.vistaInventario;
      base['estado_stock'] = this.vistaInventario === 'existencias' ? this.estadoStock : undefined;
      base['tipo_movimiento'] = this.vistaInventario === 'movimientos' ? this.tipoMovimiento : undefined;
      base['direccion'] = this.vistaInventario === 'movimientos' ? this.direccion : undefined;
    }
    if (this.activo() === 'cuentas_por_cobrar') base['estado'] = this.estadoCobranza;
    if (this.activo() === 'abastecimiento') base['estado'] = this.estadoPedido;
    return base;
  }

  private respuestaActual(): { paginacion: { total: number; total_paginas: number } } | null {
    if (this.activo() === 'ventas') return this.ventas();
    if (this.activo() === 'inventario') return this.inventario();
    if (this.activo() === 'cuentas_por_cobrar') return this.cobranza();
    return this.abastecimiento();
  }

  private descargar(archivo: Blob, nombre: string): void {
    const url = URL.createObjectURL(archivo);
    const enlace = document.createElement('a');
    enlace.href = url;
    enlace.download = nombre;
    enlace.click();
    URL.revokeObjectURL(url);
  }

  private nombreArchivo(tipo: TipoReporte): string {
    return `reporte_${tipo}_${new Date().toISOString().slice(0, 10)}`;
  }

  private fechaLocal(fecha: Date): string {
    const anio = fecha.getFullYear();
    const mes = String(fecha.getMonth() + 1).padStart(2, '0');
    const dia = String(fecha.getDate()).padStart(2, '0');
    return `${anio}-${mes}-${dia}`;
  }

  private mensajeError(error: any, alternativo = 'No fue posible cargar el reporte. Revisa los filtros e inténtalo nuevamente.'): string {
    const detalle = error?.error?.error ?? error?.error?.detail ?? error?.error?.message;
    return typeof detalle === 'string' ? detalle : alternativo;
  }
}
