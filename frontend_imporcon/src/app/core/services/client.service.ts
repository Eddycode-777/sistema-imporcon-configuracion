import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';

import {
  Cliente,
  ClientePayload,
  ConfiguracionDescuentosClientes,
  DetalleCliente,
  ListaClientes,
} from '../models/client.models';
import { environment } from '../../../environments/environment';

@Injectable({ providedIn: 'root' })
export class ClientService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiUrl}/clients/clientes`;

  listar(filtros: Record<string, string | number | boolean | null | undefined>): Observable<ListaClientes> {
    let params = new HttpParams();
    for (const [clave, valor] of Object.entries(filtros)) {
      if (valor !== null && valor !== undefined && valor !== '') params = params.set(clave, String(valor));
    }
    return this.http.get<ListaClientes>(`${this.base}/`, { params });
  }

  detalle(id: number): Observable<DetalleCliente> {
    return this.http.get<DetalleCliente>(`${this.base}/${id}/`);
  }

  crear(datos: ClientePayload): Observable<Cliente> {
    return this.http.post<Cliente>(`${this.base}/`, datos);
  }

  actualizar(id: number, datos: Partial<ClientePayload>): Observable<Cliente> {
    return this.http.patch<Cliente>(`${this.base}/${id}/`, datos);
  }

  cambiarCredito(id: number, estado_credito: string, motivo: string): Observable<Cliente> {
    return this.http.patch<Cliente>(`${this.base}/${id}/credito/`, { estado_credito, motivo });
  }

  actualizarLimitesCredito(id: number, datos: { limite_creditos_activos: number; limite_credito_bs: number; motivo: string }): Observable<Cliente> {
    return this.http.patch<Cliente>(`${this.base}/${id}/limites-credito/`, datos);
  }

  cambiarEstado(id: number, activo: boolean, motivo: string): Observable<Cliente> {
    return this.http.patch<Cliente>(`${this.base}/${id}/estado/`, { activo, motivo });
  }

  coincidencias(q: string): Observable<{ coincidencias: Cliente[] }> {
    return this.http.get<{ coincidencias: Cliente[] }>(`${this.base}/coincidencias/`, {
      params: new HttpParams().set('q', q),
    });
  }

  descuentos(): Observable<ConfiguracionDescuentosClientes> {
    return this.http.get<ConfiguracionDescuentosClientes>(`${this.base}/descuentos/`);
  }

  actualizarDescuentos(datos: { nuevo: number; fijo: number; version: string }): Observable<ConfiguracionDescuentosClientes> {
    return this.http.put<ConfiguracionDescuentosClientes>(`${this.base}/descuentos/`, datos);
  }
}
