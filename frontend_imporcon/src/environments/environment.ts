// Configuración para el entorno de DESARROLLO.
// El proxy de Angular (proxy.conf.json) redirige /api → http://localhost:8000/api
export const environment = {
  production: false,
  apiUrl: '/api',

  /**
   * devBypassAuth — SOLO para desarrollo/diseño.
   * ⚠️ Cambiado a FALSE para probar el flujo real con el backend.
   * Volver a true solo si necesitas previsualizar el dashboard sin backend activo.
   */
  devBypassAuth: false,

  /** Usuario mock inyectado cuando devBypassAuth = true */
  devUser: {
    id_usuario:      1,
    username:        'admin.demo',
    nombre_completo: 'Señora...',
    nombre_rol:      'ADMINISTRADOR' as 'ADMINISTRADOR' | 'ENCARGADO',
  },
};
