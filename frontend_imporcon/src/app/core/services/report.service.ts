import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import {
  FiltrosReporte,
  FormatoReporte,
  ReporteAbastecimientoRespuesta,
  ReporteCobranzaRespuesta,
  ReporteInventarioRespuesta,
  ReporteVentasRespuesta,
  TipoReporte,
} from '../models/report.models';

@Injectable({ providedIn: 'root' })
export class ReportService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = `${environment.apiUrl}/reports`;

  ventas(filtros: FiltrosReporte): Observable<ReporteVentasRespuesta> {
    return this.http.get<ReporteVentasRespuesta>(`${this.baseUrl}/ventas/`, { params: this.params(filtros) });
  }

  inventario(filtros: FiltrosReporte): Observable<ReporteInventarioRespuesta> {
    return this.http.get<ReporteInventarioRespuesta>(`${this.baseUrl}/inventario/`, { params: this.params(filtros) });
  }

  cuentasPorCobrar(filtros: FiltrosReporte): Observable<ReporteCobranzaRespuesta> {
    return this.http.get<ReporteCobranzaRespuesta>(`${this.baseUrl}/cuentas-por-cobrar/`, { params: this.params(filtros) });
  }

  abastecimiento(filtros: FiltrosReporte): Observable<ReporteAbastecimientoRespuesta> {
    return this.http.get<ReporteAbastecimientoRespuesta>(`${this.baseUrl}/abastecimiento/`, { params: this.params(filtros) });
  }

  exportar(tipo: TipoReporte, formato: FormatoReporte, filtros: FiltrosReporte): Observable<Blob> {
    const recurso = tipo === 'cuentas_por_cobrar' ? 'cuentas-por-cobrar' : tipo;
    return this.http.get(`${this.baseUrl}/${recurso}/exportar/`, {
      params: this.params({ ...filtros, formato, pagina: undefined, tamano: undefined }),
      responseType: 'blob',
    });
  }

  private params(filtros: FiltrosReporte): HttpParams {
    let params = new HttpParams();
    Object.entries(filtros).forEach(([clave, valor]) => {
      if (valor !== null && valor !== undefined && valor !== '') {
        params = params.set(clave, String(valor));
      }
    });
    return params;
  }
}
