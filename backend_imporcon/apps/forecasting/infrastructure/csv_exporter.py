import csv
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from apps.forecasting.application.interfaces import IExportadorDatasetDemanda
from apps.forecasting.domain.entities import DatasetDemanda


class ExportadorDatasetCSV(IExportadorDatasetDemanda):
    """Exporta CSV UTF-8 compatibles con Colab y archivos de auditoria separados."""

    def exportar(
        self,
        dataset: DatasetDemanda,
        demanda_semanal: list[dict],
        resumen_series: list[dict],
        directorio: Path,
        metadatos: dict,
    ) -> list[Path]:
        colab = directorio / "colab"
        auditoria = directorio / "auditoria"
        colab.mkdir(parents=True, exist_ok=True)
        auditoria.mkdir(parents=True, exist_ok=True)

        archivos = [
            self._escribir_dicts(colab / "demanda_semanal.csv", demanda_semanal),
            self._escribir_dicts(colab / "series_predictivas.csv", resumen_series),
            self._escribir_dicts(colab / "eventos.csv", self._eventos(dataset)),
            self._escribir_dicts(auditoria / "calendario_operativo.csv", self._calendario(dataset)),
            self._escribir_dicts(auditoria / "clientes_sinteticos.csv", [asdict(item) for item in dataset.clientes]),
            self._escribir_dicts(auditoria / "catalogo_demo.csv", [asdict(item) for item in dataset.productos]),
            self._escribir_dicts(auditoria / "pedidos_sinteticos.csv", self._pedidos(dataset)),
            self._escribir_dicts(auditoria / "detalles_pedidos_sinteticos.csv", self._detalles(dataset)),
        ]
        metadatos["archivos"] = {
            str(path.relative_to(directorio)).replace("\\", "/"): self._sha256(path)
            for path in archivos
        }
        manifiesto = directorio / "manifiesto.json"
        manifiesto.write_text(json.dumps(metadatos, ensure_ascii=False, indent=2), encoding="utf-8")
        archivos.append(manifiesto)
        return archivos

    @staticmethod
    def _escribir_dicts(path: Path, filas: list[dict]) -> Path:
        if not filas:
            raise ValueError(f"No hay filas para exportar en {path.name}.")
        columnas = list(filas[0].keys())
        with path.open("w", encoding="utf-8-sig", newline="") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=columnas, extrasaction="raise")
            escritor.writeheader()
            escritor.writerows(filas)
        return path

    @staticmethod
    def _calendario(dataset: DatasetDemanda) -> list[dict]:
        return [
            {
                "fecha": dia.fecha.isoformat(),
                "es_laborable": int(dia.es_laborable),
                "motivo_cierre": dia.motivo_cierre,
                "eventos": "|".join(dia.eventos),
                "nivel_temporada": dia.nivel_temporada,
            }
            for dia in dataset.calendario
        ]

    @staticmethod
    def _eventos(dataset: DatasetDemanda) -> list[dict]:
        return [
            {
                "evento": evento.codigo,
                "nombre": evento.nombre,
                "inicio_comercial": evento.inicio.isoformat(),
                "fin_comercial": evento.fin.isoformat(),
                "series_aplicables": "|".join(evento.series_aplicables),
            }
            for evento in dataset.eventos
        ]

    @staticmethod
    def _pedidos(dataset: DatasetDemanda) -> list[dict]:
        return [
            {
                "pedido": pedido.codigo,
                "fecha": pedido.fecha.isoformat(),
                "cliente": pedido.cliente,
                "tipo_cliente": pedido.tipo_cliente,
                "tipo_pedido": pedido.tipo_pedido,
                "origen": pedido.origen,
            }
            for pedido in dataset.pedidos
        ]

    @staticmethod
    def _detalles(dataset: DatasetDemanda) -> list[dict]:
        return [
            {
                "pedido": detalle.pedido,
                "fecha": detalle.fecha.isoformat(),
                "producto": detalle.producto,
                "serie_predictiva": detalle.serie,
                "cantidad_solicitada": detalle.cantidad_solicitada,
                "cantidad_vendida": detalle.cantidad_vendida,
                "cantidad_no_atendida": detalle.cantidad_no_atendida,
            }
            for detalle in dataset.detalles
        ]

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as archivo:
            for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
                digest.update(bloque)
        return digest.hexdigest()
