import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';

import { environment } from '../../../environments/environment';
import { Notificacion, RespuestaNotificaciones } from '../models/notification.models';

@Injectable({ providedIn: 'root' })
export class NotificationService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = `${environment.apiUrl}/notifications`;

  listar(filtros: Record<string, string | number | boolean | undefined>) {
    let params = new HttpParams();
    Object.entries(filtros).forEach(([clave, valor]) => {
      if (valor !== undefined && valor !== '') params = params.set(clave, String(valor));
    });
    return this.http.get<RespuestaNotificaciones>(`${this.baseUrl}/`, { params });
  }

  listarNoLeidas(tamano = 8) { return this.listar({ solo_no_leidas: true, tamano }); }

  contador() { return this.http.get<{ no_leidas: number }>(`${this.baseUrl}/contador/`); }
  marcarLeida(id: number) { return this.http.patch<Notificacion>(`${this.baseUrl}/${id}/leer/`, {}); }
  marcarTodasLeidas() { return this.http.post<{ actualizadas: number }>(`${this.baseUrl}/leer-todas/`, {}); }
}
