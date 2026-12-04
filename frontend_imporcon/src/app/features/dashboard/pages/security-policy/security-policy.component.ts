import { Component, inject, signal, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ReactiveFormsModule, FormBuilder, Validators } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../../../environments/environment';

interface PoliticaSeguridad {
  id_politica: number;
  max_intentos_login: number;
  duracion_bloqueo_min: number;
  longitud_min_password: number;
  vigencia_otp_min: number;
  max_intentos_otp: number;
  max_sesiones_activas: number;
  tiempo_inactividad_min: number;
  tiempo_expiracion_access_token: number;
  tiempo_expiracion_refresh_token: number;
  tiempo_expiracion_refresh_token_recordarme: number;
}

@Component({
  selector: 'app-security-policy',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: './security-policy.component.html',
  styleUrls: ['./security-policy.component.scss']
})
export class SecurityPolicyComponent implements OnInit {
  private http = inject(HttpClient);
  private fb   = inject(FormBuilder);

  politica   = signal<PoliticaSeguridad | null>(null);
  cargando   = signal(true);
  guardando  = signal(false);
  exitoMsg   = signal<string | null>(null);
  errorMsg   = signal<string | null>(null);

  policyForm = this.fb.group({
    max_intentos_login:                        [3,    [Validators.required, Validators.min(1)]],
    duracion_bloqueo_min:                      [15,   [Validators.required, Validators.min(1)]],
    longitud_min_password:                     [8,    [Validators.required, Validators.min(6)]],
    vigencia_otp_min:                          [10,   [Validators.required, Validators.min(1)]],
    max_intentos_otp:                          [5,    [Validators.required, Validators.min(1)]],
    max_sesiones_activas:                      [5,    [Validators.required, Validators.min(1)]],
    tiempo_inactividad_min:                    [30,   [Validators.required, Validators.min(1)]],
    tiempo_expiracion_access_token:            [60,   [Validators.required, Validators.min(1)]],
    tiempo_expiracion_refresh_token:           [1440, [Validators.required, Validators.min(1)]],
    tiempo_expiracion_refresh_token_recordarme:[43200,[Validators.required, Validators.min(1)]],
  });

  private readonly base = `${environment.apiUrl}/security/politica`;

  ngOnInit() {
    this.http.get<PoliticaSeguridad>(`${this.base}/`).subscribe({
      next: (p) => {
        this.politica.set(p);
        this.policyForm.patchValue(p as any);
        this.cargando.set(false);
      },
      error: (err) => {
        this.errorMsg.set(err.error?.error || 'No se pudo cargar la política de seguridad.');
        this.cargando.set(false);
      }
    });
  }

  guardar() {
    this.errorMsg.set(null); this.exitoMsg.set(null);
    if (this.policyForm.invalid) { this.policyForm.markAllAsTouched(); return; }

    this.guardando.set(true);
    this.http.patch<PoliticaSeguridad>(`${this.base}/`, this.policyForm.value).subscribe({
      next: (p) => {
        this.politica.set(p);
        this.guardando.set(false);
        this.exitoMsg.set('Política de seguridad actualizada correctamente.');
        setTimeout(() => this.exitoMsg.set(null), 5000);
      },
      error: (err) => {
        this.guardando.set(false);
        this.errorMsg.set(err.error?.error || 'Error al actualizar la política.');
      }
    });
  }
}
