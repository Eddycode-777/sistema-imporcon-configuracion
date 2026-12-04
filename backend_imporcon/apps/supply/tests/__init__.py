"""
Pruebas de integración del módulo de Abastecimiento e Importaciones.

No son pruebas de un servicio aislado: recorren el camino COMPLETO contra la base de
datos real, de HTTP a PostgreSQL y de vuelta. Es el nivel que hace falta para este
módulo, porque los fallos que importan no están en la lógica sino en las costuras
entre capas, y una prueba con repositorios falsos los pasa todos.

Ejemplos de esos fallos, que estas pruebas sí detectan:
  · El servicio pide `proveedor_id` y el modelo se llama `id_proveedor_id`. Con un
    repositorio falso la prueba pasa; contra la base, el proveedor nunca se guarda.
  · Un error de dominio que el manejador global no reconoce sale como 500 en vez de
    409, y el frontend no puede distinguir "arreglalo" de "volvé a intentar".
  · La ventana de 48 horas: con `datetime.now()` hardcodeado no se puede comprobar
    nada, así que acá se usa un reloj controlado.
"""