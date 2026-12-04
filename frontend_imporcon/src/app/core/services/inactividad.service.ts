import { Injectable, NgZone, inject, OnDestroy } from '@angular/core';
import { Router } from '@angular/router';
import { Subscription } from 'rxjs';

import { TokenService } from './token.service';
import { AuthService } from './auth.service';

/**
 * InactividadService — IMPORCON S.R.L.
 *
 * Detecta la inactividad del usuario en el navegador y cierra la sesión
 * automáticamente cuando se supera el límite configurado.
 *
 * Diseño:
 * - Escucha eventos de actividad del usuario (mouse, teclado, touch, scroll).
 * - Cada evento reinicia un timer de inactividad.
 * - Al expirar el timer, el frontend cierra la sesión de forma proactiva.
 *
 * El backend también verifica la inactividad en cada /auth/refresh/.
 * Esta capa del frontend proporciona una experiencia de usuario más limpia:
 * en lugar de esperar al próximo fallo de refresh, cierra la sesión de
 * inmediato cuando el usuario intenta interactuar tras el periodo de inactividad.
 *
 * Uso:
 * - Llamar a `iniciar(tiempoMinutos)` al completar el login.
 * - Llamar a `detener()` al cerrar sesión.
 * - El DashboardComponent es el lugar idóneo para gestionar el ciclo de vida.
 */
@Injectable({ providedIn: 'root' })
export class InactividadService implements OnDestroy {

  private readonly ngZone   = inject(NgZone);
  private readonly router   = inject(Router);
  private readonly token    = inject(TokenService);
  private readonly auth     = inject(AuthService);

  /** ID del setTimeout activo para poder cancelarlo */
  private timerId: ReturnType<typeof setTimeout> | null = null;

  /** Tiempo de inactividad máximo en milisegundos */
  private tiempoLimiteMs = 0;

  /** Suscripción al logout del auth service */
  private logoutSub: Subscription | null = null;

  /** Eventos del DOM que se consideran "actividad del usuario" */
  private readonly EVENTOS_ACTIVIDAD = [
    'mousemove',
    'mousedown',
    'keydown',
    'touchstart',
    'scroll',
    'click',
  ] as const;

  /** Handler ligado al contexto, para poder removerlo */
  private readonly _handler = () => this._reiniciarTimer();

  // ── API pública ────────────────────────────────────────────────────────────

  /**
   * Inicia el monitoreo de inactividad.
   * @param tiempoMinutos Minutos de inactividad antes de cerrar la sesión.
   *                      Debe venir de la política de seguridad del backend.
   */
  iniciar(tiempoMinutos: number): void {
    this.detener(); // Limpiar cualquier timer anterior

    // Mínimo 1 minuto para evitar configuraciones inválidas
    const minutos = Math.max(tiempoMinutos, 1);
    this.tiempoLimiteMs = minutos * 60 * 1000;

    this._registrarEventos();
    this._reiniciarTimer();
  }

  /** Detiene el monitoreo y limpia los recursos. */
  detener(): void {
    this._cancelarTimer();
    this._desregistrarEventos();
    this.logoutSub?.unsubscribe();
    this.logoutSub = null;
  }

  ngOnDestroy(): void {
    this.detener();
  }

  // ── Lógica interna ─────────────────────────────────────────────────────────

  /** Registra los listeners de actividad en el documento. */
  private _registrarEventos(): void {
    // Se ejecuta fuera de la zona de Angular para no disparar
    // detección de cambios en cada movimiento del mouse.
    this.ngZone.runOutsideAngular(() => {
      this.EVENTOS_ACTIVIDAD.forEach((evento) => {
        document.addEventListener(evento, this._handler, { passive: true });
      });
    });
  }

  /** Elimina los listeners de actividad del documento. */
  private _desregistrarEventos(): void {
    this.EVENTOS_ACTIVIDAD.forEach((evento) => {
      document.removeEventListener(evento, this._handler);
    });
  }

  /** Cancela el timer activo si existe. */
  private _cancelarTimer(): void {
    if (this.timerId !== null) {
      clearTimeout(this.timerId);
      this.timerId = null;
    }
  }

  /**
   * Reinicia el contador de inactividad.
   * Se llama tanto al iniciar como en cada evento de actividad del usuario.
   */
  private _reiniciarTimer(): void {
    this._cancelarTimer();

    // setTimeout fuera de NgZone para no disparar CD en cada reinicio
    this.ngZone.runOutsideAngular(() => {
      this.timerId = setTimeout(() => {
        // Volver a zona Angular para actualizar el estado de la UI
        this.ngZone.run(() => this._cerrarSesionPorInactividad());
      }, this.tiempoLimiteMs);
    });
  }

  /**
   * Cierra la sesión cuando el usuario supera el tiempo de inactividad.
   * Solo actúa si hay una sesión activa en memoria.
   */
  private _cerrarSesionPorInactividad(): void {
    if (!this.token.tieneSesion()) {
      this.detener();
      return;
    }

    this.detener();

    // Llamar al backend para revocar el refresh token en BD
    this.logoutSub = this.auth.cerrarSesion().subscribe({
      // El AuthService ya navega al login y limpia la sesión en el tap()
      error: () => {
        // Si el logout falla (ej. sin conexión), igual limpiamos localmente
        this.token.limpiarSesion();
        this.router.navigate(['/login']);
      },
    });
  }
}
