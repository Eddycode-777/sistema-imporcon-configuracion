import hashlib
import json


def revision_conciliacion_p3(
    fecha_finalizacion,
    fecha_catalogacion,
    vinculo_id,
    producto_id,
    presentacion_id,
    cantidad_referencia_base,
):
    """Identifica la versión cuantitativa de Recepción y P3 que se concilia."""
    datos = {
        "fecha_finalizacion": fecha_finalizacion.isoformat() if fecha_finalizacion else None,
        "fecha_catalogacion": fecha_catalogacion.isoformat() if fecha_catalogacion else None,
        "vinculo_id": vinculo_id,
        "producto_id": producto_id,
        "presentacion_id": presentacion_id,
        "cantidad_referencia_base": (
            str(cantidad_referencia_base) if cantidad_referencia_base is not None else None
        ),
    }
    huella = hashlib.sha256(
        json.dumps(datos, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return f"p3:{huella}"
