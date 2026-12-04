import { Component, inject, signal, OnInit, AfterViewInit } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { CommonModule } from '@angular/common';

import { AuthService } from '../../../core/services/auth.service';
import { VerificarOtpRequest } from '../../../core/models/auth.models';

@Component({
  selector: 'app-otp',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: './otp.component.html',
  styleUrls: ['../login/login.component.scss', './otp.component.scss']
})
export class OtpComponent implements OnInit, AfterViewInit {
  private fb = inject(FormBuilder);
  private authService = inject(AuthService);
  private router = inject(Router);

  // Datos pasados desde el login
  idUsuario: number | null = null;
  emailEnmascarado: string = '';
  recordarme: boolean = false;

  // Formulario (6 dígitos)
  otpForm = this.fb.group({
    digit1: ['', [Validators.required, Validators.maxLength(1)]],
    digit2: ['', [Validators.required, Validators.maxLength(1)]],
    digit3: ['', [Validators.required, Validators.maxLength(1)]],
    digit4: ['', [Validators.required, Validators.maxLength(1)]],
    digit5: ['', [Validators.required, Validators.maxLength(1)]],
    digit6: ['', [Validators.required, Validators.maxLength(1)]],
  });

  // Estados visuales
  cargando = signal(false);
  errorMensaje = signal<string | null>(null);

  // Animaciones (reutilizadas del login)
  scanState = signal<'scanning' | 'looping' | 'idle'>('idle');
  revealDelay = signal('440ms');
  revealDur = signal('440ms');
  isWipeReveal = signal(false);

  constructor() {
    const nav = this.router.getCurrentNavigation();
    const state = nav?.extras.state as { id_usuario: number, email: string, recordarme: boolean } | undefined;
    
    if (state) {
      this.idUsuario = state.id_usuario;
      this.emailEnmascarado = state.email;
      this.recordarme = state.recordarme;
    }
  }

  ngOnInit() {
    if (!this.idUsuario) {
      // Si entra directo sin pasar por login, lo redirigimos
      this.router.navigate(['/login']);
    }
  }

  ngAfterViewInit() {
    setTimeout(() => {
      this.startScanSequence();
    }, 150);
  }

  startScanSequence() {
    this.scanState.set('scanning');
    this.isWipeReveal.set(true);
    setTimeout(() => {
      this.scanState.set('looping');
    }, 1300);
  }

  // Auto-foco al siguiente input
  onDigitInput(event: Event, index: number) {
    const input = event.target as HTMLInputElement;
    const value = input.value;
    
    // Solo permitir números
    input.value = value.replace(/[^0-9]/g, '');
    (this.otpForm.get(`digit${index}`) as any)?.setValue(input.value);
    
    if (input.value && index < 6) {
      const nextInput = document.getElementById(`digit${index + 1}`) as HTMLInputElement;
      if (nextInput) nextInput.focus();
    }
  }

  // Retroceder con Backspace
  onKeyDown(event: KeyboardEvent, index: number) {
    if (event.key === 'Backspace') {
      const input = event.target as HTMLInputElement;
      if (!input.value && index > 1) {
        const prevInput = document.getElementById(`digit${index - 1}`) as HTMLInputElement;
        if (prevInput) {
          prevInput.focus();
          (this.otpForm.get(`digit${index - 1}`) as any)?.setValue('');
        }
      }
    }
  }

  volverAlLogin() {
    this.router.navigate(['/login']);
  }

  onSubmit() {
    this.errorMensaje.set(null);

    if (this.otpForm.invalid || !this.idUsuario) {
      this.errorMensaje.set('Por favor, ingresa los 6 dígitos.');
      return;
    }

    this.cargando.set(true);
    
    const v = this.otpForm.value;
    const codigo = `${v.digit1}${v.digit2}${v.digit3}${v.digit4}${v.digit5}${v.digit6}`;

    const dto: VerificarOtpRequest = {
      id_usuario: this.idUsuario,
      codigo_otp: codigo,   // ← corregido: el backend espera 'codigo_otp'
      recordarme: this.recordarme
    };

    this.authService.verificarOtp(dto).subscribe({
      next: () => {
        this.cargando.set(false);
        // OTP Exitoso, el token ya se guardó. Redirigimos al dashboard.
        this.router.navigate(['/dashboard']); 
      },
      error: (err) => {
        this.cargando.set(false);
        this.errorMensaje.set(err.error?.error || 'Código incorrecto o expirado.');
        this.otpForm.reset();
        document.getElementById('digit1')?.focus();
      }
    });
  }
}
