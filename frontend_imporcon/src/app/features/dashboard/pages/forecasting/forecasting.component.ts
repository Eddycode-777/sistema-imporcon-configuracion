import { CommonModule } from '@angular/common';
import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { finalize, forkJoin } from 'rxjs';

import {
  DistribucionManualFamilia,
  EscenarioPlanificacion,
  FamiliaPredictiva,
  ModeloPredictivoDisponible,
  PlanificacionCompraGuardada,
  RecomendacionCompraFamilia,
  ResultadoNecesidadCompra,
} from '../../../../core/models/forecasting.models';
import { AgenteCompra } from '../../../../core/models/supply.models';
import { ForecastingService } from '../../../../core/services/forecasting.service';
import { SupplyService } from '../../../../core/services/supply.service';

@Component({
  selector: 'app-forecasting',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './forecasting.component.html',
  styleUrl: './forecasting.component.scss',
})
export class ForecastingComponent implements OnInit {
  private readonly api = inject(ForecastingService);
  private readonly supplyApi = inject(SupplyService);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);

  readonly familias = signal<FamiliaPredictiva[]>([]);
  readonly modelos = signal<ModeloPredictivoDisponible[]>([]);
  readonly agentes = signal<AgenteCompra[]>([]);
  readonly resultado = signal<ResultadoNecesidadCompra | null>(null);
  readonly planificacion = signal<PlanificacionCompraGuardada | null>(null);
  readonly cargando = signal(false);
  readonly guardando = signal(false);
  readonly creandoPedido = signal(false);
  readonly error = signal('');
  readonly exito = signal('');
  readonly familiasSeleccionadas = signal<Set<string>>(new Set());
  readonly familiasEditadas = signal<Set<string>>(new Set());
  readonly participaciones = signal<Record<number, string>>({});

  fechaEstimadaLlegada = '';
  semanasCobertura = 4;
  escenario: EscenarioPlanificacion = 'esperado';
  agenteCompraId: number | null = null;
  private claveBorrador = '';

  ngOnInit(): void {
    const llegada = new Date();
    llegada.setMonth(llegada.getMonth() + 3);
    this.fechaEstimadaLlegada = this.fechaLocal(llegada);
    forkJoin({
      familias: this.api.listarFamilias(),
      modelos: this.api.listarModelos(),
      agentes: this.supplyApi.listarAgentes(),
    })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: ({ familias, modelos, agentes }) => {
          const disponibles = new Set(modelos.map((item) => item.familia));
          this.modelos.set(modelos);
          this.familias.set(
            familias.familias.filter((item) => item.activa && disponibles.has(item.codigo)),
          );
          this.agentes.set(agentes.agentes);
          if (agentes.agentes.length === 1) this.agenteCompraId = agentes.agentes[0].id_agente;
        },
        error: (error) => this.mostrarError(error),
      });
  }

  alternarFamilia(codigo: string): void {
    const seleccionadas = new Set(this.familiasSeleccionadas());
    seleccionadas.has(codigo) ? seleccionadas.delete(codigo) : seleccionadas.add(codigo);
    this.familiasSeleccionadas.set(seleccionadas);
    this.invalidarGuardado(true);
  }

  seleccionarTodas(): void {
    const todas = this.familias().map((item) => item.codigo);
    this.familiasSeleccionadas.set(
      this.familiasSeleccionadas().size === todas.length ? new Set() : new Set(todas),
    );
    this.invalidarGuardado(true);
  }

  generarAnalisis(): void {
    if (!this.validarFormulario()) return;
    this.cargando.set(true);
    this.error.set('');
    this.exito.set('');
    this.api
      .calcularNecesidadCompra(this.solicitud())
      .pipe(finalize(() => this.cargando.set(false)), takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (resultado) => {
          this.resultado.set(resultado);
          this.planificacion.set(null);
          this.claveBorrador = '';
          this.cargarParticipaciones(resultado);
        },
        error: (error) => this.mostrarError(error),
      });
  }

  marcarManual(familia: string, productoId: number, valor: string | number): void {
    this.participaciones.update((actuales) => ({ ...actuales, [productoId]: String(valor) }));
    this.familiasEditadas.update((actuales) => new Set(actuales).add(familia));
    this.invalidarGuardado();
  }

  aplicarDistribucion(familia: RecomendacionCompraFamilia): void {
    const manuales = this.distribucionesManualesEditadas(familia.familia);
    if (manuales === null) return;
    this.cargando.set(true);
    this.error.set('');
    this.api
      .calcularNecesidadCompra({ ...this.solicitud(), distribuciones_manuales: manuales })
      .pipe(finalize(() => this.cargando.set(false)), takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (resultado) => {
          this.resultado.set(resultado);
          this.familiasEditadas.update((actuales) =>
            new Set(actuales).add(familia.familia),
          );
          this.cargarParticipaciones(resultado, false);
          this.exito.set('Distribución manual aplicada. Las cantidades fueron recalculadas.');
        },
        error: (error) => this.mostrarError(error),
      });
  }

  guardarPlanificacion(): void {
    if (!this.resultado() || !this.validarFormulario()) return;
    const manuales = this.distribucionesManualesEditadas();
    if (manuales === null) return;
    this.guardando.set(true);
    this.error.set('');
    this.api
      .guardarPlanificacion({
        ...this.solicitud(),
        escenario: this.escenario,
        distribuciones_manuales: manuales,
      })
      .pipe(finalize(() => this.guardando.set(false)), takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (planificacion) => {
          this.planificacion.set(planificacion);
          this.resultado.set(planificacion.resultado);
          this.claveBorrador = this.generarClave();
          this.exito.set(`Planificación #${planificacion.id_planificacion} guardada.`);
        },
        error: (error) => this.mostrarError(error),
      });
  }

  crearBorradorPedido(): void {
    const planificacion = this.planificacion();
    if (!planificacion) {
      this.error.set('Guarde primero la planificación.');
      return;
    }
    if (!this.agenteCompraId) {
      this.error.set('Seleccione el agente de compra que revisará el borrador.');
      return;
    }
    if (!this.claveBorrador) this.claveBorrador = this.generarClave();
    this.creandoPedido.set(true);
    this.error.set('');
    this.api
      .crearBorradorPedido(planificacion.id_planificacion, this.agenteCompraId, this.claveBorrador)
      .pipe(finalize(() => this.creandoPedido.set(false)), takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (pedido) => {
          this.exito.set(`${pedido.numero_pedido} creado en preparación. Puede revisarlo y editarlo.`);
          this.router.navigate(['/dashboard/importaciones/pedidos', pedido.id_pedido]);
        },
        error: (error) => this.mostrarError(error),
      });
  }

  sumaFamilia(familia: RecomendacionCompraFamilia): number {
    return familia.productos.reduce(
      (total, item) => total + Number(this.participaciones()[item.producto_id] ?? 0),
      0,
    );
  }

  distribucionValida(familia: RecomendacionCompraFamilia): boolean {
    const valores = familia.productos.map((item) =>
      Number(this.participaciones()[item.producto_id] ?? 0),
    );
    return (
      valores.every((valor) => Number.isFinite(valor) && valor >= 0 && valor <= 100) &&
      Math.abs(valores.reduce((suma, valor) => suma + valor, 0) - 100) <= 0.0001
    );
  }

  estadoTexto(estado: string): string {
    return {
      calculada: 'Calculada',
      datos_incompletos: 'Datos incompletos',
      requiere_distribucion_manual: 'Distribución manual requerida',
      sin_productos: 'Sin productos clasificados',
    }[estado] ?? estado;
  }

  estadoModeloTexto(estado: string): string {
    return {
      favorable: 'Favorable',
      cautela: 'Cautela',
      no_concluyente: 'No concluyente',
    }[estado] ?? estado.replaceAll('_', ' ');
  }

  metricasModelo(familia: string): ModeloPredictivoDisponible | undefined {
    return this.modelos().find((modelo) => modelo.familia === familia);
  }

  demandaEscenario(familia: RecomendacionCompraFamilia): number {
    if (this.escenario === 'optimista') return familia.limite_inferior_cobertura;
    if (this.escenario === 'conservador') return familia.limite_superior_cobertura;
    return familia.demanda_cobertura;
  }

  advertenciasVisibles(familia: RecomendacionCompraFamilia): string[] {
    return familia.advertencias.filter(
      (advertencia) =>
        !advertencia.startsWith('Modelo demostrativo entrenado con datos sintéticos') &&
        !advertencia.startsWith('Posible demanda no atendida antes de la llegada'),
    );
  }

  escenarioTexto(): string {
    return { esperado: 'esperada', optimista: 'optimista', conservador: 'conservadora' }[
      this.escenario
    ];
  }

  private solicitud() {
    return {
      fecha_estimada_llegada: this.fechaEstimadaLlegada,
      semanas_cobertura: Number(this.semanasCobertura),
      familias: [...this.familiasSeleccionadas()],
    };
  }

  private distribucionManual(familia: RecomendacionCompraFamilia): DistribucionManualFamilia | null {
    if (!familia.productos.length) return null;
    return {
      familia: familia.familia,
      participaciones: familia.productos.map((item) => ({
        producto_id: item.producto_id,
        porcentaje: Number(this.participaciones()[item.producto_id] ?? 0),
      })),
    };
  }

  private distribucionesManualesEditadas(
    incluirFamilia?: string,
  ): DistribucionManualFamilia[] | null {
    const resultado = this.resultado();
    if (!resultado) return [];
    const manuales = resultado.recomendaciones
      .filter(
        (item) =>
          this.familiasEditadas().has(item.familia) || item.familia === incluirFamilia,
      )
      .map((item) => this.distribucionManual(item))
      .filter((item): item is DistribucionManualFamilia => item !== null);
    const valorInvalido = manuales.find((item) =>
      item.participaciones.some(
        (participacion) =>
          !Number.isFinite(participacion.porcentaje) ||
          participacion.porcentaje < 0 ||
          participacion.porcentaje > 100,
      ),
    );
    if (valorInvalido) {
      this.error.set(
        `La distribución manual de ${valorInvalido.familia} contiene un porcentaje inválido.`,
      );
      return null;
    }
    const invalida = manuales.find(
      (item) => Math.abs(item.participaciones.reduce((suma, p) => suma + p.porcentaje, 0) - 100) > 0.0001,
    );
    if (invalida) {
      this.error.set(`La distribución manual de ${invalida.familia} debe sumar 100 % antes de guardar.`);
      return null;
    }
    return manuales;
  }

  private cargarParticipaciones(resultado: ResultadoNecesidadCompra, limpiarEditadas = true): void {
    const valores: Record<number, string> = {};
    for (const familia of resultado.recomendaciones) {
      for (const producto of familia.productos) {
        valores[producto.producto_id] = producto.participacion_porcentual ?? '0.0000';
      }
    }
    this.participaciones.set(valores);
    if (limpiarEditadas) this.familiasEditadas.set(new Set());
  }

  private validarFormulario(): boolean {
    if (!this.fechaEstimadaLlegada) {
      this.error.set('Seleccione la fecha estimada de llegada.');
      return false;
    }
    if (this.semanasCobertura < 1 || this.semanasCobertura > 26) {
      this.error.set('La cobertura debe estar entre 1 y 26 semanas.');
      return false;
    }
    if (!this.familiasSeleccionadas().size) {
      this.error.set('Seleccione al menos una familia predictiva.');
      return false;
    }
    return true;
  }

  invalidarGuardado(limpiarAnalisis = false): void {
    this.planificacion.set(null);
    this.claveBorrador = '';
    this.exito.set('');
    if (limpiarAnalisis) {
      this.resultado.set(null);
      this.participaciones.set({});
      this.familiasEditadas.set(new Set());
    }
  }

  private mostrarError(error: any): void {
    this.error.set(error?.error?.error || error?.error?.detail || 'No fue posible completar la operación.');
  }

  private generarClave(): string {
    return globalThis.crypto?.randomUUID?.() ?? `plan-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  }

  private fechaLocal(fecha: Date): string {
    const desplazamiento = fecha.getTimezoneOffset() * 60000;
    return new Date(fecha.getTime() - desplazamiento).toISOString().slice(0, 10);
  }
}
