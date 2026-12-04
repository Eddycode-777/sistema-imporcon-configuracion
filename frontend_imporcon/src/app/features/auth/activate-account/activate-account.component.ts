import { Component, inject, signal, OnInit, AfterViewInit } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators, AbstractControl, ValidationErrors } from '@angular/forms';
import { Router, ActivatedRoute } from '@angular/router';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';

import { environment } from '../../../../environments/environment';

function passwordsIgualesValidator(g: AbstractControl): ValidationErrors | null {
  const pass    = g.get('nueva_contrasena')?.value;
  const confirm = g.get('confirmar_contrasena')?.value;
  return pass === confirm ? null : { mismatch: true };
}

@Component({
  selector: 'app-activate-account',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: './activate-account.component.html',
  styleUrls: ['../../auth/login/login.component.scss']
})
export class ActivateAccountComponent implements OnInit, AfterViewInit {
  private fb    = inject(FormBuilder);
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private http  = inject(HttpClient);

  // El token viene en el query param: /activar-cuenta?token=XXXXX
  tokenActivacion: string | null = null;
  tokenValido = signal<boolean | null>(null); // null = comprobando

  activationForm = this.fb.group(
    {
      nueva_contrasena:     ['', [Validators.required, Validators.minLength(8)]],
      confirmar_contrasena: ['', [Validators.required]],
    },
    { validators: passwordsIgualesValidator }
  );

  cargando     = signal(false);
  exito        = signal(false);
  errorMensaje = signal<string | null>(null);
  mostrarPass  = signal(false);

  // Animaciones
  scanState    = signal<'scanning' | 'looping' | 'idle'>('idle');
  isWipeReveal = signal(false);

  ngOnInit() {
    this.tokenActivacion = this.route.snapshot.queryParamMap.get('token');
    if (!this.tokenActivacion) {
      // Sin token en la URL → enlace inválido
      this.tokenValido.set(false);
    } else {
      this.tokenValido.set(true);
    }
  }

  ngAfterViewInit() {
    setTimeout(() => {
      this.scanState.set('scanning');
      this.isWipeReveal.set(true);
      setTimeout(() => this.scanState.set('looping'), 1300);
    }, 150);
  }

  togglePass() { this.mostrarPass.update(v => !v); }
  volverAlLogin() { this.router.navigate(['/login']); }

  onSubmit() {
    this.errorMensaje.set(null);

    if (this.activationForm.invalid) {
      if (this.activationForm.errors?.['mismatch']) {
        this.errorMensaje.set('Las contraseñas no coinciden.');
      } else {
        this.errorMensaje.set('Completa los campos correctamente.');
      }
      this.activationForm.markAllAsTouched();
      return;
    }

    this.cargando.set(true);

    // DTO exacto que espera ActivarCuentaSerializer del backend
    const dto = {
      token_activacion:     this.tokenActivacion!,
      nueva_contrasena:     this.activationForm.value.nueva_contrasena!,
      confirmar_contrasena: this.activationForm.value.confirmar_contrasena!,
    };

    this.http.post(`${environment.apiUrl}/security/usuarios/activar-cuenta/`, dto).subscribe({
      next: () => {
        this.cargando.set(false);
        this.exito.set(true);
        setTimeout(() => this.router.navigate(['/login']), 4000);
      },
      error: (err) => {
        this.cargando.set(false);
        this.errorMensaje.set(err.error?.error || 'El enlace de activación es inválido o ya expiró.');
      }
    });
  }
}
