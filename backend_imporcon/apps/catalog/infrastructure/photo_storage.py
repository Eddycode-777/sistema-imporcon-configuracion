from uuid import uuid4

from django.core.files.storage import default_storage

from apps.catalog.application.interfaces import IAlmacenFotosCatalogo


class AlmacenFotosCatalogoDjango(IAlmacenFotosCatalogo):
    carpeta = "catalogo/productos"

    def guardar(self, archivo):
        extension = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[archivo.content_type]
        ruta = default_storage.save(f"{self.carpeta}/{uuid4().hex}{extension}", archivo)
        return default_storage.url(ruta)

    def eliminar(self, referencia):
        prefijo = default_storage.base_url.rstrip("/") + "/"
        if referencia.startswith(prefijo):
            default_storage.delete(referencia[len(prefijo):])
