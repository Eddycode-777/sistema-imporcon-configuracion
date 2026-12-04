import hashlib
import json
import math
from datetime import date
from decimal import Decimal
from pathlib import Path
from threading import RLock

from apps.forecasting.application.interfaces import IRepositorioModelosPredictivos
from apps.forecasting.domain.entities import (
    ConfiguracionModeloPredictivo,
    EntradaModeloPredictivo,
    PrediccionModeloPredictivo,
)
from apps.forecasting.domain.exceptions import (
    FamiliaPredictivaNoDisponible,
    PaqueteModelosInvalido,
)


class RepositorioModelosProphet(IRepositorioModelosPredictivos):
    """Carga, verifica y reutiliza los artefactos JSON exportados desde Prophet."""

    def __init__(self, directorio: Path):
        self._directorio = Path(directorio)
        self._configuraciones = None
        self._configuraciones_crudas = None
        self._metadata = None
        self._modelos = {}
        self._bloqueo = RLock()

    def listar_configuraciones(self) -> tuple[ConfiguracionModeloPredictivo, ...]:
        self._cargar_catalogo()
        return tuple(sorted(self._configuraciones.values(), key=lambda item: item.familia))

    def obtener_configuracion(self, familia: str) -> ConfiguracionModeloPredictivo:
        self._cargar_catalogo()
        try:
            return self._configuraciones[familia]
        except KeyError as exc:
            raise FamiliaPredictivaNoDisponible() from exc

    def obtener_trazabilidad(self, familias: tuple[str, ...]) -> dict:
        """Devuelve un snapshot JSON del paquete y los modelos seleccionados."""
        self._cargar_catalogo()
        normalizadas = tuple(dict.fromkeys(item.strip().upper() for item in familias))
        faltantes = [item for item in normalizadas if item not in self._configuraciones_crudas]
        if faltantes:
            raise FamiliaPredictivaNoDisponible()

        configuraciones = [self._configuraciones_crudas[item] for item in normalizadas]
        contenido_firma = {
            "metadata": self._metadata,
            "configuraciones": configuraciones,
        }
        identificador = hashlib.sha256(
            json.dumps(
                contenido_firma,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        fecha_corte = max(
            date.fromisoformat(str(item["fecha_final"])[:10])
            for item in configuraciones
        )
        parametros = {}
        metricas = {}
        artefactos = {}
        for item in configuraciones:
            familia = str(item["serie_predictiva"]).strip().upper()
            parametros[familia] = {
                clave: valor
                for clave, valor in item.items()
                if clave not in {"metricas_evaluacion", "archivo_modelo", "sha256_modelo"}
            }
            metricas[familia] = item.get("metricas_evaluacion", {})
            artefactos[familia] = {
                "archivo_modelo": item["archivo_modelo"],
                "sha256_modelo": item["sha256_modelo"],
            }
        return {
            "identificador_paquete": identificador,
            "version_dataset": str(self._metadata.get("version_dataset", "sin_version")),
            "origen_datos": str(self._metadata["origen_datos"]),
            "fecha_corte": fecha_corte,
            "fecha_entrenamiento": self._metadata.get("fecha_entrenamiento"),
            "parametros": parametros,
            "metricas": metricas,
            "artefactos": {
                "modelos": artefactos,
                "versiones": self._metadata.get("versiones", {}),
                "evaluacion": self._metadata.get("evaluacion", {}),
                "sha256_configuracion_entrenamiento": self._metadata.get(
                    "sha256_configuracion_etapa3"
                ),
            },
        }

    def predecir(
        self,
        configuracion: ConfiguracionModeloPredictivo,
        entradas: tuple[EntradaModeloPredictivo, ...],
    ) -> tuple[PrediccionModeloPredictivo, ...]:
        try:
            import numpy as np
            import pandas as pd

            modelo = self._cargar_modelo(configuracion)
            filas = [
                {"ds": entrada.semana, **dict(entrada.regresores)}
                for entrada in entradas
            ]
            with self._bloqueo:
                estado_aleatorio = np.random.get_state()
                try:
                    np.random.seed(int(self._metadata["semilla"]))
                    pronostico = modelo.predict(pd.DataFrame(filas))
                finally:
                    np.random.set_state(estado_aleatorio)
            resultados = []
            for entrada, (_, fila) in zip(entradas, pronostico.iterrows(), strict=True):
                valores = [fila["yhat"], fila["yhat_lower"], fila["yhat_upper"]]
                if configuracion.transformacion == "log1p":
                    valores = [math.expm1(float(valor)) for valor in valores]
                elif configuracion.transformacion != "original":
                    raise ValueError("Transformacion de modelo no soportada.")
                decimales = tuple(Decimal(str(valor)) for valor in valores)
                if not all(valor.is_finite() for valor in decimales):
                    raise ValueError("El modelo produjo valores no finitos.")
                resultados.append(
                    PrediccionModeloPredictivo(
                        semana=entrada.semana,
                        estimacion=decimales[0],
                        limite_inferior=decimales[1],
                        limite_superior=decimales[2],
                    )
                )
            return tuple(resultados)
        except PaqueteModelosInvalido:
            raise
        except Exception as exc:
            raise PaqueteModelosInvalido(
                "No fue posible ejecutar el modelo predictivo configurado."
            ) from exc

    def _cargar_catalogo(self) -> None:
        with self._bloqueo:
            if self._configuraciones is not None:
                return
            try:
                ruta_config = self._directorio / "configuracion_modelos.json"
                ruta_metadata = self._directorio / "metadata_entrenamiento.json"
                configuraciones = json.loads(ruta_config.read_text(encoding="utf-8"))
                metadata = json.loads(ruta_metadata.read_text(encoding="utf-8"))
                if not isinstance(configuraciones, list) or not configuraciones:
                    raise ValueError("Configuraciones vacias.")
                origen = metadata["origen_datos"]
                estados_aceptados = {
                    str(estado).strip().lower()
                    for estado in metadata["despliegue"]["estados_aceptados"]
                }
                if not estados_aceptados:
                    raise ValueError("Politica de despliegue vacia.")
                catalogo = {}
                configuraciones_crudas = {}
                for item in configuraciones:
                    archivo = str(item["archivo_modelo"])
                    if Path(archivo).name != archivo:
                        raise ValueError("Nombre de artefacto inseguro.")
                    familia = str(item["serie_predictiva"]).strip().upper()
                    if familia in catalogo:
                        raise ValueError("Familia duplicada.")
                    estado = str(
                        item["metricas_evaluacion"]["estado_final"]
                    ).strip().lower()
                    if estado not in estados_aceptados:
                        raise ValueError("Estado de modelo no autorizado para despliegue.")
                    metricas = item["metricas_evaluacion"]
                    wape = Decimal(str(metricas["WAPE"]))
                    sesgo = Decimal(str(metricas["sesgo"]))
                    if not wape.is_finite() or not sesgo.is_finite():
                        raise ValueError("Metricas de evaluacion no finitas.")
                    configuraciones_crudas[familia] = item
                    catalogo[familia] = ConfiguracionModeloPredictivo(
                        familia=familia,
                        transformacion=str(item["transformacion"]),
                        regresores=tuple(item["regresores"]),
                        fecha_corte=date.fromisoformat(str(item["fecha_final"])[:10]),
                        estado=estado,
                        origen_datos=str(origen),
                        archivo_modelo=archivo,
                        sha256_modelo=str(item["sha256_modelo"]),
                        wape=wape,
                        sesgo=sesgo,
                    )
                if len(catalogo) != int(metadata["despliegue"]["modelos_exportados"]):
                    raise ValueError("Cantidad de modelos inconsistente.")
                self._configuraciones = catalogo
                self._configuraciones_crudas = configuraciones_crudas
                self._metadata = metadata
            except Exception as exc:
                raise PaqueteModelosInvalido(
                    "La configuracion del paquete predictivo es invalida."
                ) from exc

    def _cargar_modelo(self, configuracion: ConfiguracionModeloPredictivo):
        with self._bloqueo:
            if configuracion.familia in self._modelos:
                return self._modelos[configuracion.familia]
            try:
                import prophet
                from prophet.serialize import model_from_json

                version_esperada = str(self._metadata["versiones"]["prophet"])
                if prophet.__version__ != version_esperada:
                    raise ValueError("Version de Prophet incompatible.")
                ruta = self._directorio / "modelos" / configuracion.archivo_modelo
                contenido = ruta.read_text(encoding="utf-8")
                huella = hashlib.sha256(contenido.encode("utf-8")).hexdigest()
                if huella != configuracion.sha256_modelo:
                    raise ValueError("La huella del modelo no coincide.")
                modelo = model_from_json(contenido)
                self._modelos[configuracion.familia] = modelo
                return modelo
            except Exception as exc:
                raise PaqueteModelosInvalido(
                    "El artefacto del modelo no pudo cargarse de forma segura."
                ) from exc
