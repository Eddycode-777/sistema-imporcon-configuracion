import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../../environments/environment';
import {
  Usuario,
  CrearUsuarioRequest,
  ActualizarUsuarioRequest,
  CambiarEstadoRequest,
  RolSistema,
} from '../models/user.models';

@Injectable({ providedIn: 'root' })
export class UserService {
  private readonly http = inject(HttpClient);
  private readonly base = `${environment.apiUrl}/security/usuarios`;
  private readonly rolesUrl = `${environment.apiUrl}/security/roles/`;

  /** Obtiene los roles configurados para construir el selector del formulario. */
  getRolesDisponibles(): Observable<RolSistema[]> {
    return this.http.get<RolSistema[]>(this.rolesUrl);
  }

  /** Obtiene la lista de todos los usuarios (posiblemente con paginación/filtros en el futuro) */
  getUsuarios(): Observable<Usuario[]> {
    return this.http.get<Usuario[]>(`${this.base}/`);
  }

  /** Obtiene los detalles de un usuario específico */
  getUsuario(id: number): Observable<Usuario> {
    return this.http.get<Usuario>(`${this.base}/${id}/`);
  }

  /** Crea un nuevo usuario y le envía el correo de invitación automáticamente */
  crearUsuario(dto: CrearUsuarioRequest): Observable<Usuario> {
    return this.http.post<Usuario>(`${this.base}/`, dto);
  }

  /** Actualiza los datos de un usuario existente */
  actualizarUsuario(id: number, dto: ActualizarUsuarioRequest): Observable<Usuario> {
    return this.http.patch<Usuario>(`${this.base}/${id}/`, dto);
  }

  /** Bloquea, desbloquea o inactiva a un usuario con un motivo auditable */
  cambiarEstado(id: number, dto: CambiarEstadoRequest): Observable<unknown> {
    // El backend usa PATCH en /api/security/usuarios/{id}/estado/
    return this.http.patch(`${this.base}/${id}/estado/`, dto);
  }

  /** Reenvía el correo de activación de cuenta si el usuario no lo recibió o expiró */
  reenviarInvitacion(username: string): Observable<unknown> {
    return this.http.post(`${this.base}/reenviar-invitacion/`, { username });
  }

  /** Activa o desactiva la autenticación de dos factores */
  actualizar2FA(dto: { contrasena_actual: string; usa_2fa: boolean }): Observable<Usuario> {
    return this.http.patch<Usuario>(`${this.base}/me/2fa/`, dto);
  }

  /** Sube una nueva foto de perfil */
  subirAvatar(file: File): Observable<Usuario> {
    const formData = new FormData();
    formData.append('avatar', file);
    return this.http.post<Usuario>(`${this.base}/me/avatar/`, formData);
  }
}
