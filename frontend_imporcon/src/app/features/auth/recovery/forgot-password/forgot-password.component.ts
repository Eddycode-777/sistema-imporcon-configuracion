import { Component, inject, signal, AfterViewInit } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { CommonModule } from '@angular/common';

import { AuthService } from '../../../../core/services/auth.service';
import { SolicitarRecuperacionRequest } from '../../../../core/models/auth.models';

@Component({
  selector: 'app-forgot-password',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, RouterLink],
  templateUrl: './forgot-password.component.html',
  styleUrls: ['../../login/login.component.scss']
})
export class ForgotPasswordComponent implements AfterViewInit {
  private fb = inject(FormBuilder);
  private authService = inject(AuthService);
  private router = inject(Router);

  recoveryForm = this.fb.group({
    email: ['', [Validators.required, Validators.email]]
  });

  cargando = signal(false);
  exito = signal(false);
  errorMensaje = signal<string | null>(null);

  // Simulación CAPTCHA
  captchaEstado = signal<'inactivo' | 'verificando' | 'verificado'>('inactivo');
  captchaToken = signal<string | null>(null);

  // Animaciones
  scanState = signal<'scanning' | 'looping' | 'idle'>('idle');
  revealDelay = signal('440ms');
  revealDur = signal('440ms');
  isWipeReveal = signal(false);

  ngAfterViewInit() {
    setTimeout(() => {
      this.scanState.set('scanning');
      this.isWipeReveal.set(true);
      setTimeout(() => this.scanState.set('looping'), 1300);
    }, 150);
  }

  simularCaptcha() {
    if (this.captchaEstado() !== 'inactivo') return;
    this.captchaEstado.set('verificando');
    setTimeout(() => {
      this.captchaEstado.set('verificado');
      this.captchaToken.set('simulated-turnstile-token');
    }, 1400);
  }

  volverAlLogin() {
    this.router.navigate(['/login']);
  }

  onSubmit() {
    this.errorMensaje.set(null);

    if (this.recoveryForm.invalid) {
      this.recoveryForm.markAllAsTouched();
      return;
    }

    if (this.captchaEstado() !== 'verificado' || !this.captchaToken()) {
      this.errorMensaje.set('Por favor, completa la verificación de seguridad.');
      return;
    }

    this.cargando.set(true);

    const dto: SolicitarRecuperacionRequest = {
      email: this.recoveryForm.value.email!,
      captcha_token: this.captchaToken()!
    };

    this.authService.solicitarRecuperacionPassword(dto).subscribe({
      next: () => {
        this.cargando.set(false);
        this.exito.set(true);
      },
      error: (err) => {
        this.cargando.set(false);
        this.errorMensaje.set(err.error?.error || 'No se pudo enviar el correo de recuperación.');
      }
    });
  }
}
