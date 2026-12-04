"""
Capa de presentación — Abastecimiento e Importaciones.

Acá vive todo lo que habla HTTP: serializers, permisos, vistas y rutas. Esta capa
traduce entre el mundo de la petición y los DTOs de aplicación.

Regla de la capa: no se importan entidades de dominio ni modelos Django. Las vistas
reciben DTOs y devuelven DTOs. Si una vista necesita leer el modelo, es que se está
saltando una capa, y el síntoma aparece como un acoplamiento que después cuesta
deshacer.
"""