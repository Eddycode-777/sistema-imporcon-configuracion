import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  FamiliaPredictiva,
  ModeloPredictivoDisponible,
  BorradorPedidoCreado,
  GuardarPlanificacionCompra,
  PlanificacionCompraGuardada,
  ResultadoNecesidadCompra,
  ResultadoPlanificacionPronostico,
  SolicitudNecesidadCompra,
  SolicitudPlanificacionPronostico,
} from '../models/forecasting.models';

@Injectable({ providedIn: 'root' })
export class ForecastingService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiUrl}/forecasting`;

  listarFamilias(): Observable<{ familias: FamiliaPredictiva[] }> {
    return this.http.get<{ familias: FamiliaPredictiva[] }>(`${this.base}/familias/`);
  }

  listarModelos(): Observable<ModeloPredictivoDisponible[]> {
    return this.http.get<ModeloPredictivoDisponible[]>(`${this.base}/modelos/`);
  }

  generarPlanificacion(
    solicitud: SolicitudPlanificacionPronostico,
  ): Observable<ResultadoPlanificacionPronostico> {
    return this.http.post<ResultadoPlanificacionPronostico>(
      `${this.base}/pronosticos/planificacion/`,
      solicitud,
    );
  }

  calcularNecesidadCompra(
    solicitud: SolicitudNecesidadCompra,
  ): Observable<ResultadoNecesidadCompra> {
    return this.http.post<ResultadoNecesidadCompra>(
      `${this.base}/necesidades-compra/`,
      solicitud,
    );
  }

  guardarPlanificacion(
    solicitud: GuardarPlanificacionCompra,
  ): Observable<PlanificacionCompraGuardada> {
    return this.http.post<PlanificacionCompraGuardada>(
      `${this.base}/planificaciones/`,
      solicitud,
    );
  }

  listarPlanificaciones(): Observable<{ planificaciones: PlanificacionCompraGuardada[] }> {
    return this.http.get<{ planificaciones: PlanificacionCompraGuardada[] }>(
      `${this.base}/planificaciones/`,
    );
  }

  crearBorradorPedido(
    planificacionId: number,
    agenteCompraId: number,
    claveIdempotencia: string,
  ): Observable<BorradorPedidoCreado> {
    return this.http.post<BorradorPedidoCreado>(
      `${this.base}/planificaciones/${planificacionId}/crear-borrador-pedido/`,
      {
        agente_compra_id: agenteCompraId,
        clave_idempotencia: claveIdempotencia,
      },
    );
  }
}
