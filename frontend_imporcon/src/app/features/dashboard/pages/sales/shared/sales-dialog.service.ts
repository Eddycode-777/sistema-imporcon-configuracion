import { Injectable, signal } from '@angular/core';
import { Observable, finalize } from 'rxjs';
import { ActionDialogType } from '../../../../../shared/components/action-dialog/action-dialog.component';

export interface SalesDialogState {
  title: string;
  message: string;
  type: ActionDialogType;
  confirmText: string;
  cancelText: string;
  inputLabel?: string;
  inputType?: 'text' | 'number';
  inputPlaceholder?: string;
  inputRequired?: boolean;
}

interface ConfirmAction<T> {
  title: string;
  message: string;
  request: (input: string) => Observable<T>;
  successTitle?: string;
  successMessage: string | ((result: T) => string);
  confirmText?: string;
  cancelText?: string;
  inputLabel?: string;
  inputType?: 'text' | 'number';
  inputPlaceholder?: string;
  inputRequired?: boolean;
  errorMessage?: string;
  onSuccess?: (result: T) => void;
  afterAccept?: (result: T) => void;
}

@Injectable({ providedIn: 'root' })
export class SalesDialogService {
  readonly dialog = signal<SalesDialogState | null>(null);
  readonly loading = signal(false);

  private pending: ((input: string) => void) | null = null;
  private afterAccept: (() => void) | null = null;

  confirm<T>(options: ConfirmAction<T>): void {
    this.afterAccept = null;
    this.pending = input => {
      this.loading.set(true);
      options.request(input).pipe(finalize(() => this.loading.set(false))).subscribe({
        next: result => {
          this.pending = null;
          options.onSuccess?.(result);
          const message = typeof options.successMessage === 'function'
            ? options.successMessage(result)
            : options.successMessage;
          this.afterAccept = options.afterAccept ? () => options.afterAccept!(result) : null;
          this.dialog.set({
            title: options.successTitle || 'Operación completada',
            message,
            type: 'success',
            confirmText: 'Aceptar',
            cancelText: 'Cancelar',
          });
        },
        error: error => this.error(error, options.errorMessage),
      });
    };
    this.dialog.set({
      title: options.title,
      message: options.message,
      type: 'confirm',
      confirmText: options.confirmText || 'Confirmar',
      cancelText: options.cancelText || 'Cancelar',
      inputLabel: options.inputLabel,
      inputType: options.inputType,
      inputPlaceholder: options.inputPlaceholder,
      inputRequired: options.inputRequired,
    });
  }

  success(title: string, message: string, afterAccept?: () => void): void {
    this.pending = null;
    this.afterAccept = afterAccept || null;
    this.loading.set(false);
    this.dialog.set({title, message, type: 'success', confirmText: 'Aceptar', cancelText: 'Cancelar'});
  }

  error(error: unknown, fallback = 'No fue posible completar la operación.'): void {
    this.pending = null;
    this.afterAccept = null;
    this.loading.set(false);
    this.dialog.set({
      title: 'No se pudo completar la operación',
      message: this.extractMessage(error, fallback),
      type: 'error',
      confirmText: 'Aceptar',
      cancelText: 'Cancelar',
    });
  }

  accept(input = ''): void {
    if (this.dialog()?.type === 'confirm' && this.pending) {
      this.pending(input);
      return;
    }
    const callback = this.afterAccept;
    this.close();
    callback?.();
  }

  close(force = false): void {
    if (this.loading() && !force) return;
    if (force) this.loading.set(false);
    this.dialog.set(null);
    this.pending = null;
    this.afterAccept = null;
  }

  private extractMessage(error: any, fallback: string): string {
    const value = error?.error?.error ?? error?.error?.detail ?? error?.error ?? error?.message;
    if (!value) return fallback;
    if (typeof value === 'string') return value;
    if (Array.isArray(value)) return value.map(item => this.valueToText(item)).filter(Boolean).join(' ');
    if (typeof value === 'object') {
      const messages = Object.values(value).flatMap(item => Array.isArray(item) ? item : [item]).map(item => this.valueToText(item)).filter(Boolean);
      return messages.join(' ') || fallback;
    }
    return String(value);
  }

  private valueToText(value: unknown): string {
    if (typeof value === 'string') return value;
    if (value && typeof value === 'object') return Object.values(value).map(item => this.valueToText(item)).filter(Boolean).join(' ');
    return value == null ? '' : String(value);
  }
}
