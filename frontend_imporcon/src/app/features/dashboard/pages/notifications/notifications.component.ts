import { CommonModule } from '@angular/common';
import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { finalize } from 'rxjs';

import { Notificacion, RespuestaNotificaciones } from '../../../../core/models/notification.models';
import { NotificationService } from '../../../../core/services/notification.service';
import { ActionDialogComponent, ActionDialogType } from '../../../../shared/components/action-dialog/action-dialog.component';

interface DialogoNotificacion {
  title: string;
  message: string;
  type: ActionDialogType;
  confirmText: string;
  cancelText: string;
}

@Component({
  selector: 'app-notifications',
  standalone: true,
  imports: [CommonModule, FormsModule, ActionDialogComponent],
  templateUrl: './notifications.component.html',
  styleUrl: './notifications.component.scss',
})
export class NotificationsComponent implements OnInit {
  private readonly api = inject(NotificationService);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);

  readonly datos = signal<RespuestaNotificaciones | null>(null);
  readonly pendientes = signal(0);
  readonly cargando = signal(false);
  readonly procesando = signal(false);
  readonly error = signal('');
  readonly mensaje = signal('');
  readonly dialogo = signal<DialogoNotificacion | null>(null);
  readonly pagina = signal(1);

  busqueda = '';
  estado = 'todos';
  tipo = '';
  nivel = '';
  vigencia = 'todas';

  ngOnInit(): void { this.cargar(); }

  cargar(): void {
    this.cargando.set(true);
    this.error.set('');
    this.api.listar({
      pagina: this.pagina(), tamano: 12, q: this.busqueda.trim(), estado: this.estado,
      tipo: this.tipo, nivel: this.nivel, vigencia: this.vigencia,
    }).pipe(
      finalize(() => this.cargando.set(false)),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe({
      next: (respuesta) => {
        this.datos.set(respuesta);
        this.cargarContador();
      },
      error: (e) => this.error.set(e?.error?.error || 'No fue posible cargar el historial de notificaciones.'),
    });
  }

  buscar(): void { this.pagina.set(1); this.cargar(); }

  limpiar(): void {
    this.busqueda = '';
    this.estado = 'todos';
    this.tipo = '';
    this.nivel = '';
    this.vigencia = 'todas';
    this.buscar();
  }

  irPagina(pagina: number): void {
    const total = this.datos()?.paginacion.total_paginas ?? 1;
    if (pagina < 1 || pagina > total || pagina === this.pagina()) return;
    this.pagina.set(pagina);
    this.cargar();
  }

  marcarLeida(notificacion: Notificacion, abrir = false): void {
    if (notificacion.leida) {
      if (abrir && notificacion.ruta) this.router.navigateByUrl(notificacion.ruta);
      return;
    }
    this.procesando.set(true);
    this.api.marcarLeida(notificacion.id_notificacion).pipe(
      finalize(() => this.procesando.set(false)),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe({
      next: () => {
        this.actualizarLocal(notificacion.id_notificacion);
        this.pendientes.update((valor) => Math.max(0, valor - 1));
        if (abrir && notificacion.ruta) this.router.navigateByUrl(notificacion.ruta);
        else this.mostrarMensaje('Notificación marcada como leída.');
      },
      error: (e) => this.error.set(e?.error?.error || 'No fue posible actualizar la notificación.'),
    });
  }

  abrir(notificacion: Notificacion): void { this.marcarLeida(notificacion, true); }

  solicitarMarcarTodas(): void {
    this.dialogo.set({
      title: 'Marcar todas como leídas',
      message: 'Las notificaciones pendientes permanecerán en el historial, pero dejarán de aparecer como nuevas.',
      type: 'confirm', confirmText: 'Marcar todas', cancelText: 'Cancelar',
    });
  }

  aceptarDialogo(): void {
    if (this.dialogo()?.type !== 'confirm') { this.dialogo.set(null); return; }
    this.procesando.set(true);
    this.api.marcarTodasLeidas().pipe(
      finalize(() => this.procesando.set(false)),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe({
      next: (respuesta) => {
        this.dialogo.set(null);
        this.pendientes.set(0);
        this.mostrarMensaje(respuesta.actualizadas
          ? `${respuesta.actualizadas} notificación(es) fueron marcadas como leídas.`
          : 'No había notificaciones pendientes.');
        this.cargar();
      },
      error: (e) => {
        this.dialogo.set(null);
        this.error.set(e?.error?.error || 'No fue posible actualizar las notificaciones.');
      },
    });
  }

  cerrarDialogo(): void { if (!this.procesando()) this.dialogo.set(null); }

  icono(tipo: Notificacion['tipo']): string {
    return ({
      stock_bajo: 'bxs-error', producto_agotado: 'bxs-x-circle', pedido_preparado: 'bxs-check-circle',
      cuota_vencida: 'bxs-wallet', llegada_proxima: 'bxs-ship',
    } as Record<Notificacion['tipo'], string>)[tipo];
  }

  etiquetaTipo(tipo: Notificacion['tipo']): string {
    return ({
      stock_bajo: 'Stock bajo', producto_agotado: 'Producto agotado', pedido_preparado: 'Pedido preparado',
      cuota_vencida: 'Cuota vencida', llegada_proxima: 'Llegada próxima',
    } as Record<Notificacion['tipo'], string>)[tipo];
  }

  private cargarContador(): void {
    this.api.contador().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (respuesta) => this.pendientes.set(respuesta.no_leidas),
    });
  }

  private actualizarLocal(id: number): void {
    this.datos.update((actual) => actual ? {
      ...actual,
      resultados: actual.resultados.map((item) => item.id_notificacion === id
        ? { ...item, leida: true, fecha_leida: new Date().toISOString() }
        : item),
    } : actual);
  }

  private mostrarMensaje(texto: string): void {
    this.mensaje.set(texto);
    window.setTimeout(() => this.mensaje.set(''), 3500);
  }
}
