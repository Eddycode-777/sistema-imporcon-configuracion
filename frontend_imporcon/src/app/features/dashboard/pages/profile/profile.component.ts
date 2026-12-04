import { Component, inject, signal, OnInit, computed } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators, AbstractControl, ValidationErrors } from '@angular/forms';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { HttpClient } from '@angular/common/http';

import { TokenService } from '../../../../core/services/token.service';
import { UserService } from '../../../../core/services/user.service';
import { AuthService } from '../../../../core/services/auth.service';
import { environment } from '../../../../../environments/environment';
import { Usuario } from '../../../../core/models/user.models';
import { finalize } from 'rxjs';
import { ActionDialogComponent, ActionDialogType } from '../../../../shared/components/action-dialog/action-dialog.component';

function passwordsIgualesValidator(g: AbstractControl): ValidationErrors | null {
  const n = g.get('nueva_contrasena')?.value;
  const c = g.get('confirmar_contrasena')?.value;
  return n === c ? null : { mismatch: true };
}

type TabActiva = 'info' | 'security';
type DialogoPerfil = {title:string;message:string;type:ActionDialogType;confirmText:string;cancelText:string};

@Component({
  selector: 'app-profile',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, ActionDialogComponent],
  templateUrl: './profile.component.html',
  styleUrls: ['./profile.component.scss']
})
export class ProfileComponent implements OnInit {
  private fb          = inject(FormBuilder);
  private tokenSvc    = inject(TokenService);
  private userSvc     = inject(UserService);
  private authSvc     = inject(AuthService);
  private http        = inject(HttpClient);

  // ── Estado ──────────────────────────────────────────────────────────────────
  readonly sesion      = this.tokenSvc.usuarioActual;
  readonly iniciales   = computed(() => {
    const nombre = this.sesion()?.nombre_completo ?? '';
    return nombre.split(' ').slice(0, 2).map(p => p[0]?.toUpperCase() ?? '').join('');
  });
  readonly nombreRol = computed(() => {
    const roles: Record<string, string> = {
      ADMINISTRADOR: 'Administrador',
      ENCARGADO: 'Encargado de almacÃ©n',
      AUXILIAR: 'Auxiliar de almacÃ©n',
    };
    return roles[this.sesion()?.nombre_rol ?? ''] ?? 'Usuario';
  });
  
  // URL base para los assets estáticos del backend
  readonly baseUrl = environment.production 
    ? environment.apiUrl.replace('/api', '') 
    : 'http://localhost:8000';

  tabActiva        = signal<TabActiva>('info');
  perfilCompleto   = signal<Usuario | null>(null);
  cargandoPerfil   = signal(true);
  
  // Avatar
  subiendoAvatar   = signal(false);
  
  // Formulario info personal
  infoForm = this.fb.group({
    nombre_completo: ['', [Validators.required, Validators.minLength(3)]],
  });
  guardandoInfo    = signal(false);

  // Formulario 2FA
  twoFactorForm = this.fb.group({
    usa_2fa: [false],
    contrasena_actual: ['', [Validators.required]],
  });
  guardando2FA     = signal(false);

  // Formulario cambio de contraseña
  passForm = this.fb.group(
    {
      contrasena_actual:    ['', [Validators.required]],
      nueva_contrasena:     ['', [Validators.required, Validators.minLength(8)]],
      confirmar_contrasena: ['', [Validators.required]],
    },
    { validators: passwordsIgualesValidator }
  );
  guardandoPass    = signal(false);
  mostrarPass      = signal(false);
  readonly dialogo = signal<DialogoPerfil | null>(null);
  readonly procesandoDialogo = signal(false);
  private accionPendiente: (() => void) | null = null;

  // ── Lifecycle ────────────────────────────────────────────────────────────────
  ngOnInit() {
    const id = this.sesion()?.id_usuario;
    if (!id) return;

    this.userSvc.getUsuario(id).subscribe({
      next: (u) => {
        this.perfilCompleto.set(u);
        this.infoForm.patchValue({ nombre_completo: u.nombre_completo });
        this.twoFactorForm.patchValue({ usa_2fa: u.usa_2fa });
        this.cargandoPerfil.set(false);
      },
      error: () => {
        // Si falla la API, cargamos lo que tenemos en memoria del token
        const s = this.sesion();
        if (s) {
          this.infoForm.patchValue({ nombre_completo: s.nombre_completo });
        }
        this.cargandoPerfil.set(false);
      }
    });
  }

  // ── Acciones ─────────────────────────────────────────────────────────────────
  cambiarTab(tab: TabActiva) {
    this.tabActiva.set(tab);
  }

  guardarInfo() {
    if (this.infoForm.invalid) { this.infoForm.markAllAsTouched(); this.mostrarError(null, 'Revise el nombre completo antes de guardar.'); return; }

    const id = this.sesion()?.id_usuario;
    if (!id) return;

    this.pedirConfirmacion('Guardar información personal','Se actualizará el nombre visible de su cuenta. ¿Desea continuar?','Guardar cambios',()=>this.ejecutarGuardarInfo(id));
  }

  private ejecutarGuardarInfo(id: number) {
    this.guardandoInfo.set(true);
    this.procesandoDialogo.set(true);
    this.userSvc.actualizarUsuario(id, { nombre_completo: this.infoForm.value.nombre_completo! }).pipe(finalize(()=>{this.guardandoInfo.set(false);this.procesandoDialogo.set(false);})).subscribe({
      next: (u) => {
        const sesionActual = this.sesion();
        if (sesionActual) {
          const tokenActual = this.tokenSvc.obtenerToken();
          this.tokenSvc.guardarSesion(tokenActual!, { ...sesionActual, nombre_completo: u.nombre_completo });
        }
        this.perfilCompleto.set(u);
        this.mostrarResultado('Información actualizada','Su nombre visible fue actualizado correctamente.');
      },
      error: (err) => this.mostrarError(err,'No se pudo actualizar el nombre.')
    });
  }

  onAvatarSelected(event: Event) {
    const file = (event.target as HTMLInputElement).files?.[0];
    if (!file) return;

    this.subiendoAvatar.set(true);
    this.userSvc.subirAvatar(file).pipe(finalize(()=>this.subiendoAvatar.set(false))).subscribe({
      next: (u) => {
        this.perfilCompleto.set(u);
        this.mostrarResultado('Avatar actualizado','La imagen de su perfil fue actualizada correctamente.');
      },
      error: (err) => this.mostrarError(err,'No se pudo actualizar el avatar.')
    });
  }

  guardar2FA() {
    if (this.twoFactorForm.invalid) { this.twoFactorForm.markAllAsTouched(); this.mostrarError(null,'Ingrese su contraseña actual para guardar la configuración de seguridad.'); return; }

    const activar=!!this.twoFactorForm.value.usa_2fa;
    this.pedirConfirmacion(activar?'Activar autenticación de dos factores':'Desactivar autenticación de dos factores',activar?'Se solicitará un código OTP en sus próximos inicios de sesión.':'Su cuenta dejará de solicitar el código OTP al iniciar sesión.','Guardar preferencias',()=>this.ejecutarGuardar2FA());
  }

  private ejecutarGuardar2FA() {
    this.guardando2FA.set(true);
    this.procesandoDialogo.set(true);
    const dto = {
      usa_2fa: this.twoFactorForm.value.usa_2fa!,
      contrasena_actual: this.twoFactorForm.value.contrasena_actual!
    };

    this.userSvc.actualizar2FA(dto).pipe(finalize(()=>{this.guardando2FA.set(false);this.procesandoDialogo.set(false);})).subscribe({
      next: (u) => {
        this.perfilCompleto.set(u);
        this.twoFactorForm.patchValue({ contrasena_actual: '' });
        this.twoFactorForm.markAsUntouched();
        this.mostrarResultado('Preferencias actualizadas','La configuración de autenticación de dos factores fue actualizada correctamente.');
      },
      error: (err) => this.mostrarError(err,'No se pudieron actualizar las preferencias de 2FA.')
    });
  }

  cambiarPassword() {
    if (this.passForm.invalid) {
      if (this.passForm.errors?.['mismatch']) {
        this.mostrarError(null,'Las contraseñas nuevas no coinciden.');
      } else {
        this.mostrarError(null,'Complete todos los campos correctamente.');
      }
      this.passForm.markAllAsTouched();
      return;
    }

    this.pedirConfirmacion('Cambiar contraseña','La contraseña de acceso de su cuenta será reemplazada. ¿Desea continuar?','Actualizar contraseña',()=>this.ejecutarCambioPassword());
  }

  private ejecutarCambioPassword() {
    this.guardandoPass.set(true);
    this.procesandoDialogo.set(true);

    // DTO exacto de CambiarContrasenaSerializer del backend
    const dto = {
      contrasena_actual:    this.passForm.value.contrasena_actual!,
      nueva_contrasena:     this.passForm.value.nueva_contrasena!,
      confirmar_contrasena: this.passForm.value.confirmar_contrasena!,
    };

    this.http.post(`${environment.apiUrl}/security/auth/cambiar-password/`, dto).pipe(finalize(()=>{this.guardandoPass.set(false);this.procesandoDialogo.set(false);})).subscribe({
      next: () => {
        this.passForm.reset();
        this.mostrarResultado('Contraseña actualizada','Su contraseña fue actualizada correctamente.');
      },
      error: (err) => this.mostrarError(err,'La contraseña actual es incorrecta o no se pudo completar la operación.')
    });
  }

  togglePass() { this.mostrarPass.update(v => !v); }

  aceptarDialogo():void{if(this.dialogo()?.type==='confirm'&&this.accionPendiente){this.accionPendiente();return;}this.cerrarDialogo();}
  cerrarDialogo():void{if(this.procesandoDialogo())return;this.dialogo.set(null);this.accionPendiente=null;}
  private pedirConfirmacion(title:string,message:string,confirmText:string,accion:()=>void):void{this.accionPendiente=accion;this.dialogo.set({title,message,type:'confirm',confirmText,cancelText:'Cancelar'});}
  private mostrarResultado(title:string,message:string,type:ActionDialogType='success'):void{this.accionPendiente=null;this.procesandoDialogo.set(false);this.dialogo.set({title,message,type,confirmText:'Aceptar',cancelText:'Cancelar'});}
  private mostrarError(error:any,fallback:string):void{this.mostrarResultado('No se pudo completar la operación',this.extraerError(error,fallback),'error');}
  private extraerError(error:any,fallback:string):string{const value=error?.error?.error??error?.error?.detail??error?.error;if(typeof value==='string')return value;if(value&&typeof value==='object'){const first=Object.values(value)[0];if(Array.isArray(first))return String(first[0]);if(first)return String(first);}return fallback;}
}
