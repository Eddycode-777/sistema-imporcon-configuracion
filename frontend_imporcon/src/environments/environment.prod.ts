// Configuración para el entorno de PRODUCCIÓN.
// Apunta a la URL real del servidor de producción.
export const environment = {
  production: true,
  // Nginx publica frontend y API bajo el mismo origen en staging/producción.
  apiUrl: '/api',

  // El bypass NUNCA aplica en producción (además está protegido por production: true)
  devBypassAuth: false,
  devUser: {
    id_usuario:      0,
    username:        '',
    nombre_completo: '',
    nombre_rol:      'ADMINISTRADOR' as 'ADMINISTRADOR' | 'ENCARGADO',
  },
};

