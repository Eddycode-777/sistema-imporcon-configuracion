import { Component, inject, signal, AfterViewInit } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators, AbstractControl, ValidationErrors } from '@angular/forms';
import { Router } from '@angular/router';
import { CommonModule } from '@angular/common';

import { AuthService } from '../../../../core/services/auth.service';
import { CambiarPasswordRecuperacionRequest } from '../../../../core/models/auth.models';

/** Validador que exige que 'nueva_contrasena' y 'confirmar_contrasena' sean iguales. */
function passwordsIgualesValidator(g: AbstractControl): ValidationErrors | null {
  const pass    = g.get('nueva_contrasena')?.value;
  const confirm = g.get('confirmar_contrasena')?.value;
  return pass === confirm ? null : { mismatch: true };
}

@Component({
  selector: 'app-reset-password',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: './reset-password.component.html',
  styleUrls: ['../../login/login.component.scss']
})
export class ResetPasswordComponent implements AfterViewInit {
  private fb          = inject(FormBuilder);
  private authService = inject(AuthService);
  private router      = inject(Router);

  /**
   * Formulario con los 4 campos que exige el backend:
   *   email, codigo_otp, nueva_contrasena, confirmar_contrasena
   * (coincide con CambiarContrasenaRecuperacionSerializer)
   */
  resetForm = this.fb.group(
    {
      email:                ['', [Validators.required, Validators.email]],
      codigo_otp:           ['', [Validators.required, Validators.minLength(6), Validators.maxLength(6)]],
      nueva_contrasena:     ['', [Validators.required, Validators.minLength(8)]],
      confirmar_contrasena: ['', [Validators.required]],
    },
    { validators: passwordsIgualesValidator }
  );

  cargando        = signal(false);
  exito           = signal(false);
  errorMensaje    = signal<string | null>(null);
  mostrarPassword = signal(false);

  // Animaciones
  scanState    = signal<'scanning' | 'looping' | 'idle'>('idle');
  isWipeReveal = signal(false);

  ngAfterViewInit() {
    setTimeout(() => {
      this.scanState.set('scanning');
      this.isWipeReveal.set(true);
      setTimeout(() => this.scanState.set('looping'), 1300);
    }, 150);
  }

  togglePasswordVisibility() {
    this.mostrarPassword.update(v => !v);
  }

  volverAlLogin() {
    this.router.navigate(['/login']);
  }

  onSubmit() {
    this.errorMensaje.set(null);

    if (this.resetForm.invalid) {
      if (this.resetForm.errors?.['mismatch']) {
        this.errorMensaje.set('Las contraseñas no coinciden.');
      } else {
        this.errorMensaje.set('Por favor, completa todos los campos correctamente.');
      }
      this.resetForm.markAllAsTouched();
      return;
    }

    this.cargando.set(true);

    // DTO exacto que espera CambiarContrasenaRecuperacionSerializer del backend
    const dto: CambiarPasswordRecuperacionRequest = {
      email:                this.resetForm.value.email!,
      codigo_otp:           this.resetForm.value.codigo_otp!,
      nueva_contrasena:     this.resetForm.value.nueva_contrasena!,
      confirmar_contrasena: this.resetForm.value.confirmar_contrasena!,
    };

    this.authService.cambiarPasswordRecuperacion(dto).subscribe({
      next: () => {
        this.cargando.set(false);
        this.exito.set(true);
        setTimeout(() => this.router.navigate(['/login']), 4000);
      },
      error: (err) => {
        this.cargando.set(false);
        this.errorMensaje.set(err.error?.error || 'El código es inválido o ya expiró.');
      }
    });
  }
}
