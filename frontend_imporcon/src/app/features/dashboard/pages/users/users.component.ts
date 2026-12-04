import { Component, inject, signal, OnInit, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';

import { UserService } from '../../../../core/services/user.service';
import { Usuario } from '../../../../core/models/user.models';
import {
  UserFormModalComponent,
  UsuarioGuardadoEvent,
} from './components/user-form-modal/user-form-modal.component';
import {
  ActionDialogComponent,
  ActionDialogType,
} from '../../../../shared/components/action-dialog/action-dialog.component';

interface DialogState {
  title: string;
  message: string;
  type: ActionDialogType;
  confirmText: string;
  cancelText: string;
}

@Component({
  selector: 'app-users',
  standalone: true,
  imports: [CommonModule, UserFormModalComponent, ActionDialogComponent],
  templateUrl: './users.component.html',
  styleUrls: ['./users.component.scss']
})
export class UsersComponent implements OnInit {
  private userService = inject(UserService);

  // Estado
  usuarios = signal<Usuario[]>([]);
  loading = signal<boolean>(true);
  filtro = signal<string>('');

  // Computado — filtrado
  usuariosFiltrados = computed(() => {
    const term = this.filtro().toLowerCase();
    if (!term) return this.usuarios();
    return this.usuarios().filter(u =>
      u.nombre_completo.toLowerCase().includes(term) ||
      u.username.toLowerCase().includes(term) ||
      u.email.toLowerCase().includes(term)
    );
  });

  // Paginación (UI)
  readonly paginaTamanio = 10;
  paginaActual = signal<number>(1);

  totalPaginas = computed(() =>
    Math.max(1, Math.ceil(this.usuariosFiltrados().length / this.paginaTamanio))
  );

  usuariosPagina = computed(() => {
    const inicio = (this.paginaActual() - 1) * this.paginaTamanio;
    return this.usuariosFiltrados().slice(inicio, inicio + this.paginaTamanio);
  });

  irPagina(p: number): void {
    if (p >= 1 && p <= this.totalPaginas()) this.paginaActual.set(p);
  }

  // Modal
  modalVisible = signal(false);
  usuarioEditando = signal<Usuario | null>(null);
  dialog = signal<DialogState | null>(null);
  procesandoAccion = signal(false);
  private accionPendiente: (() => void) | null = null;

  ngOnInit() {
    this.cargarUsuarios();
  }

  cargarUsuarios() {
    this.loading.set(true);
    this.userService.getUsuarios().subscribe({
      next: (data) => {
        this.usuarios.set(data);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
        // Aquí podrías mostrar una notificación toast de error
      }
    });
  }

  buscar(event: Event) {
    const input = event.target as HTMLInputElement;
    this.filtro.set(input.value);
    this.paginaActual.set(1); // volver a la primera página al buscar
  }

  abrirModalCrear() {
    this.usuarioEditando.set(null);
    this.modalVisible.set(true);
  }

  abrirModalEditar(usuario: Usuario) {
    this.usuarioEditando.set(usuario);
    this.modalVisible.set(true);
  }

  cerrarModal() {
    this.modalVisible.set(false);
    this.usuarioEditando.set(null);
  }

  usuarioGuardado(event: UsuarioGuardadoEvent): void {
    this.cargarUsuarios();
    const creado = event.tipo === 'creado';
    this.mostrarResultado(
      creado ? 'Usuario creado' : 'Datos actualizados',
      creado
        ? `El usuario “${event.usuario.nombre_completo}” fue creado correctamente. Se envió el enlace de activación a ${event.usuario.email}.`
        : `Los datos de “${event.usuario.nombre_completo}” se actualizaron correctamente.`,
    );
  }

  nombreVisibleRol(nombreRol: Usuario['nombre_rol']): string {
    if (nombreRol === 'ENCARGADO') return 'Jefe de Almacén';
    if (nombreRol === 'AUXILIAR') return 'Auxiliar';
    return 'Administrador';
  }

  private mostrarConfirmacion(
    title: string,
    message: string,
    confirmText: string,
    action: () => void,
  ): void {
    this.accionPendiente = action;
    this.dialog.set({ title, message, type: 'confirm', confirmText, cancelText: 'Cancelar' });
  }

  private mostrarResultado(title: string, message: string, type: ActionDialogType = 'success'): void {
    this.accionPendiente = null;
    this.procesandoAccion.set(false);
    this.dialog.set({ title, message, type, confirmText: 'Aceptar', cancelText: 'Cancelar' });
  }

  aceptarDialogo(): void {
    if (this.dialog()?.type === 'confirm' && this.accionPendiente) {
      this.procesandoAccion.set(true);
      this.accionPendiente();
      return;
    }
    this.cerrarDialogo();
  }

  cerrarDialogo(): void {
    if (this.procesandoAccion()) return;
    this.dialog.set(null);
    this.accionPendiente = null;
  }

  private mensajeError(err: HttpErrorResponse, fallback: string): string {
    const body = err?.error;
    if (typeof body?.error === 'string') return body.error;
    if (typeof body?.detail === 'string') return body.detail;

    if (body && typeof body === 'object') {
      const primerError = Object.values(body).flat().find((value) => typeof value === 'string');
      if (typeof primerError === 'string') return primerError;
    }
    return fallback;
  }

  cambiarEstado(usuario: Usuario) {
    const desactivar = usuario.estado_usuario === 'ACTIVO';
    const nuevoEstado = desactivar ? 'INACTIVO' : 'ACTIVO';
    const motivo = desactivar ? 'Desactivación administrativa' : 'Activación administrativa';

    this.mostrarConfirmacion(
      desactivar ? 'Desactivar usuario' : 'Activar usuario',
      desactivar
        ? `¿Deseas desactivar a “${usuario.nombre_completo}”? No podrá iniciar sesión hasta que vuelvas a activarlo.`
        : `¿Deseas activar a “${usuario.nombre_completo}”? El usuario recuperará el acceso al sistema.`,
      desactivar ? 'Desactivar' : 'Activar',
      () => {
        this.userService.cambiarEstado(usuario.id_usuario, { nuevo_estado: nuevoEstado, motivo }).subscribe({
          next: () => {
            this.cargarUsuarios();
            this.mostrarResultado(
              desactivar ? 'Usuario desactivado' : 'Usuario activado',
              `“${usuario.nombre_completo}” fue ${desactivar ? 'desactivado' : 'activado'} correctamente.`,
            );
          },
          error: (err) => this.mostrarResultado(
            'No se pudo completar la acción',
            this.mensajeError(err, 'No se pudo cambiar el estado del usuario.'),
            'error',
          ),
        });
      },
    );
  }

  reenviarInvitacion(usuario: Usuario) {
    this.mostrarConfirmacion(
      'Reenviar activación',
      `Se enviará un nuevo enlace de activación a ${usuario.email}. ¿Deseas continuar?`,
      'Reenviar',
      () => {
        this.userService.reenviarInvitacion(usuario.username).subscribe({
          next: () => this.mostrarResultado(
            'Enlace enviado',
            `El enlace de activación fue enviado correctamente a ${usuario.email}.`,
          ),
          error: (err) => this.mostrarResultado(
            'No se pudo enviar el enlace',
            this.mensajeError(err, 'No se pudo reenviar el enlace de activación.'),
            'error',
          ),
        });
      },
    );
  }
}
