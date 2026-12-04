import { Component, EventEmitter, Input, Output, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { CommonModule } from '@angular/common';

import { UserService } from '../../../../../../core/services/user.service';
import { Usuario, CrearUsuarioRequest, ActualizarUsuarioRequest, RolSistema } from '../../../../../../core/models/user.models';

export interface UsuarioGuardadoEvent {
  tipo: 'creado' | 'actualizado';
  usuario: Usuario;
}

@Component({
  selector: 'app-user-form-modal',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule],
  templateUrl: './user-form-modal.component.html',
  styleUrls: ['./user-form-modal.component.scss']
})
export class UserFormModalComponent implements OnInit {
  @Input() usuario: Usuario | null = null;
  @Output() cerrar = new EventEmitter<void>();
  @Output() guardado = new EventEmitter<UsuarioGuardadoEvent>();

  private fb = inject(FormBuilder);
  private userService = inject(UserService);

  userForm = this.fb.group({
    username: ['', [Validators.required, Validators.minLength(3)]],
    nombre_completo: ['', [Validators.required]],
    email: ['', [Validators.required, Validators.email]],
    id_rol: [null as number | null, [Validators.required]]
  });

  cargando = signal(false);
  errorMensaje = signal<string | null>(null);
  rolesDisponibles = signal<RolSistema[]>([]);

  ngOnInit() {
    this.cargarRoles();

    if (this.usuario) {
      // Modo edición
      this.userForm.patchValue({
        username: this.usuario.username,
        nombre_completo: this.usuario.nombre_completo,
        email: this.usuario.email,
        id_rol: this.usuario.id_rol
      });
      // Username y Email no se pueden editar en el backend según el serializer
      this.userForm.get('username')?.disable();
      this.userForm.get('email')?.disable();

      if (this.usuario.nombre_rol === 'ADMINISTRADOR') {
        this.userForm.get('id_rol')?.disable();
      }
    }
  }

  private cargarRoles(): void {
    this.userService.getRolesDisponibles().subscribe({
      next: (roles) => {
        const disponibles = roles.filter((rol) => rol.nombre_rol !== 'ADMINISTRADOR');
        this.rolesDisponibles.set(disponibles);

        if (!this.usuario && disponibles.length > 0) {
          this.userForm.get('id_rol')?.setValue(disponibles[0].id_rol);
        }
      },
      error: () => this.errorMensaje.set('No se pudieron cargar los roles disponibles.'),
    });
  }

  nombreVisibleRol(rol: RolSistema): string {
    return rol.nombre_rol === 'ENCARGADO' ? 'Jefe de Almacén' : 'Auxiliar';
  }

  cerrarModal() {
    this.cerrar.emit();
  }

  onSubmit() {
    this.errorMensaje.set(null);
    if (this.userForm.invalid) {
      this.userForm.markAllAsTouched();
      return;
    }

    this.cargando.set(true);

    if (this.usuario) {
      // Editar
      const dto: ActualizarUsuarioRequest = {
        nombre_completo: this.userForm.value.nombre_completo!,
      };

      if (this.usuario.nombre_rol !== 'ADMINISTRADOR') {
        dto.id_rol = Number(this.userForm.value.id_rol);
      }
      
      this.userService.actualizarUsuario(this.usuario.id_usuario, dto).subscribe({
        next: (usuario) => {
          this.cargando.set(false);
          this.cerrarModal();
          this.guardado.emit({ tipo: 'actualizado', usuario });
        },
        error: (err) => {
          this.cargando.set(false);
          this.errorMensaje.set(err.error?.error || 'Error al actualizar el usuario.');
        }
      });
    } else {
      // Crear
      const dto: CrearUsuarioRequest = {
        username: this.userForm.get('username')!.value!,
        nombre_completo: this.userForm.get('nombre_completo')!.value!,
        email: this.userForm.get('email')!.value!,
        id_rol: Number(this.userForm.get('id_rol')!.value)
      };

      this.userService.crearUsuario(dto).subscribe({
        next: (usuario) => {
          this.cargando.set(false);
          this.cerrarModal();
          this.guardado.emit({ tipo: 'creado', usuario });
        },
        error: (err) => {
          this.cargando.set(false);
          this.errorMensaje.set(err.error?.error || 'Error al crear el usuario.');
        }
      });
    }
  }
}
