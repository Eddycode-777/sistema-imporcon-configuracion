import { Component, inject, signal, OnInit, AfterViewInit } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';

import { AuthService } from '../../../core/services/auth.service';
import { TokenService } from '../../../core/services/token.service';
import { LoginRequest } from '../../../core/models/auth.models';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, RouterLink],
  templateUrl: './login.component.html',
  styleUrls: ['./login.component.scss']
})
export class LoginComponent implements OnInit, AfterViewInit {
  private fb = inject(FormBuilder);
  private authService = inject(AuthService);
  private router = inject(Router);
  private tokenService = inject(TokenService);

  // Formulario
  loginForm = this.fb.group({
    username: ['', [Validators.required]],
    password: ['', [Validators.required]],
    recordarme: [false]
  });

  // Estados visuales
  mostrarPassword = signal(false);
  cargando = signal(false);
  errorMensaje = signal<string | null>(null);

  // Estado del CAPTCHA simulado
  captchaEstado = signal<'inactivo' | 'verificando' | 'verificado'>('inactivo');
  captchaToken = signal<string | null>(null);

  // --- Animaciones ---
  // Estado del escáner
  scanState = signal<'scanning' | 'looping' | 'idle'>('idle');
  revealDelay = signal('440ms');
  revealDur = signal('440ms');
  isWipeReveal = signal(false);

  ngOnInit() {
    // Inicialización del componente
  }

  ngAfterViewInit() {
    // Dar un tick al navegador
    setTimeout(() => {
      this.startScanSequence();
    }, 150);
  }

  startScanSequence() {
    this.scanState.set('scanning');
    this.isWipeReveal.set(true); // Disparamos la clase CSS en el momento exacto
    setTimeout(() => {
      this.scanState.set('looping');
    }, 1300);
  }





  // Funciones de la UI
  togglePasswordVisibility() {
    this.mostrarPassword.update(v => !v);
  }

  simularCaptcha() {
    if (this.captchaEstado() !== 'inactivo') return;
    this.captchaEstado.set('verificando');
    setTimeout(() => {
      this.captchaEstado.set('verificado');
      this.captchaToken.set('simulated-turnstile-token');
    }, 1400);
  }

  onSubmit() {
    this.errorMensaje.set(null);

    if (this.loginForm.invalid) {
      this.loginForm.markAllAsTouched();
      return;
    }

    if (this.captchaEstado() !== 'verificado' || !this.captchaToken()) {
      this.errorMensaje.set('Por favor, completa la verificación de seguridad.');
      return;
    }

    this.cargando.set(true);

    const dto: LoginRequest = {
      username: this.loginForm.value.username!,
      contrasena: this.loginForm.value.password!,
      captcha_token: this.captchaToken()!,
      recordarme: this.loginForm.value.recordarme || false
    };

    this.authService.iniciarSesion(dto).subscribe({
      next: (res) => {
        this.cargando.set(false);
        if (res.requiere_otp) {
          this.router.navigate(['/verificar-otp'], { 
            state: { id_usuario: res.id_usuario, email: res.email_enmascarado, recordarme: dto.recordarme }
          });
        } else {
          this.tokenService.guardarSesion(res.access_token!, {
            id_usuario: res.id_usuario ?? 0,
            username: res.username!,
            nombre_completo: res.nombre_completo!,
            nombre_rol: res.nombre_rol!,
          });
          this.router.navigate(['/dashboard']);
        }
      },
      error: (err) => {
        this.cargando.set(false);
        this.errorMensaje.set(err.error?.error || 'Usuario o contraseña incorrectos.');
      }
    });
  }
}
