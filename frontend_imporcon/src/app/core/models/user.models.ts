/**
 * Modelos de datos para el módulo de Gestión de Usuarios.
 */

export interface Usuario {
  id_usuario: number;
  username: string;
  email: string;
  nombre_completo: string;
  estado_usuario: 'ACTIVO' | 'INACTIVO' | 'BLOQUEADO';
  fecha_creacion: string;
  ultimo_acceso: string | null;
  id_rol: number;
  nombre_rol: string;
  usa_2fa: boolean;
  avatar: string | null;
}

export interface CrearUsuarioRequest {
  username: string;
  nombre_completo: string;
  email: string;
  id_rol: number;
}

export interface ActualizarUsuarioRequest {
  nombre_completo?: string;
  id_rol?: number;
}

export interface CambiarEstadoRequest {
  nuevo_estado: 'ACTIVO' | 'INACTIVO' | 'BLOQUEADO';
  motivo: string;
}

export interface RolSistema {
  id_rol: number;
  nombre_rol: 'ADMINISTRADOR' | 'ENCARGADO' | 'AUXILIAR';
  descripcion: string;
}
