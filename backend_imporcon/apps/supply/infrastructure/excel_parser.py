"""Lectura segura del Excel de cierre. Analizar nunca escribe en la base de datos."""

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook


ALIASES = {
    "codigo": {"item", "item no", "item n", "item number", "codigo", "codigo item", "code"},
    "descripcion": {"description", "descripcion", "product", "producto"},
    "cantidad": {"qty", "quantity", "quantity units", "total pcs", "cantidad", "pcs"},
    "unidad": {"unit", "units", "meas unit", "unidad"},
    "cartones": {"carton", "cartons", "ctn", "ctns", "total ctns", "cartones"},
    "cbm": {"cbm", "total cbm", "cbm total", "volume"},
    "fob": {"fob", "fob usd", "price fob us", "unit price usd", "precio fob"},
    "rmb": {"rmb", "unit price rmb", "precio rmb"},
    "proveedor": {"supplier", "proveedor", "factory", "shop n", "shop no", "shop na"},
}
ESTADOS = {"en bodega": "en_bodega", "queda en bodega": "en_bodega", "queda en botega": "en_bodega",
           "en almacen": "en_bodega", "warehouse": "en_bodega", "no entrega": "no_entregada",
           "no entregada": "no_entregada", "no entregado": "no_entregada", "not delivered": "no_entregada"}
CODIGO_RE = re.compile(r"^\d+\s*-\s*\S+")


def normalizar(valor):
    texto = "" if valor is None else str(valor).strip().lower()
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


def _decimal(valor):
    if valor in (None, ""):
        return None
    try:
        return Decimal(str(valor).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def _mapear_columnas(ws):
    mejor = (None, {})
    for numero in range(1, min(ws.max_row, 30) + 1):
        mapa = {}
        for columna, celda in enumerate(ws[numero], 1):
            texto = normalizar(celda.value)
            for campo, aliases in ALIASES.items():
                if texto in aliases and campo not in mapa:
                    mapa[campo] = columna
        if len(mapa) > len(mejor[1]):
            mejor = (numero, mapa)
    return mejor


def _tipo(mapa, nombre):
    campos = set(mapa)
    estado = ESTADOS.get(normalizar(nombre))
    # Una hoja interna cuyo nombre declara un estado tiene prioridad sobre su firma
    # de cotización RMB: el precio existe, pero no convierte la carga en embarcada.
    if estado and {"codigo", "cantidad"}.issubset(campos):
        return "estado", ["estado"], estado
    candidatos = []
    # Precio identifica mejor la fuente que cartones/CBM, pues la hoja interna real
    # también contiene datos logísticos.
    if {"codigo", "cantidad", "fob"}.issubset(campos):
        candidatos.append("invoice")
    elif {"codigo", "cantidad", "rmb"}.issubset(campos):
        candidatos.append("cotizacion_interna")
    elif {"codigo", "cantidad", "cartones", "cbm"}.issubset(campos):
        candidatos.append("packing_list")
    return candidatos[0] if len(candidatos) == 1 else None, candidatos, estado


def _extraer_encabezado(libro):
    """Toma la primera ocurrencia inequívoca de Packing/Invoice."""
    resultado = {}
    patron_contenedor = re.compile(r"\b([A-Z]{4}\d{7})\s*/\s*([A-Z0-9-]+)\b", re.I)
    for ws in libro.worksheets:
        _, mapa = _mapear_columnas(ws)
        tipo, _, _ = _tipo(mapa, ws.title)
        if tipo not in {"packing_list", "invoice"}:
            continue
        for row in range(1, min(ws.max_row, 60) + 1):
            for col in range(1, ws.max_column + 1):
                etiqueta = normalizar(ws.cell(row, col).value)
                debajo = ws.cell(row + 1, col).value if row < ws.max_row else None
                if etiqueta == "invoice n date" and debajo and "numero_invoice" not in resultado:
                    coincidencia = re.search(r"\d+", str(debajo))
                    if coincidencia: resultado["numero_invoice"] = coincidencia.group()
                elif etiqueta == "vessel flight n" and debajo and "buque" not in resultado:
                    resultado["buque"] = str(debajo).strip()
                elif etiqueta == "port of loading" and debajo and "puerto_origen" not in resultado:
                    resultado["puerto_origen"] = str(debajo).strip()
                elif etiqueta == "port of discharge" and debajo and "puerto_destino" not in resultado:
                    resultado["puerto_destino"] = str(debajo).strip()
                elif etiqueta == "container n seal n" and debajo:
                    coincidencia = patron_contenedor.search(str(debajo).strip())
                    if coincidencia:
                        resultado.setdefault("codigo_contenedor", coincidencia.group(1).upper())
                        resultado.setdefault("numero_sello", coincidencia.group(2).upper())
        if {"codigo_contenedor", "numero_sello", "buque", "puerto_origen", "puerto_destino"}.issubset(resultado):
            break
    return resultado


def analizar_excel(archivo):
    libro = load_workbook(archivo, data_only=True, read_only=False)
    pestanas = []
    for ws in libro.worksheets:
        fila, mapa = _mapear_columnas(ws)
        tipo, candidatos, estado = _tipo(mapa, ws.title)
        pestanas.append({"nombre": ws.title, "fila_encabezado": fila, "columnas": mapa,
                         "tipo_sugerido": tipo, "candidatos": candidatos,
                         "estado_sugerido": estado, "requiere_decision": tipo is None})
    return {"pestanas": pestanas, "requiere_decisiones": any(p["requiere_decision"] for p in pestanas),
            "encabezado_sugerido": _extraer_encabezado(libro)}


def _valor(ws, fila, mapa, campo):
    columna = mapa.get(campo)
    return ws.cell(fila, columna).value if columna else None


def _grupo_fusionado(ws, fila, columna):
    if not columna:
        return None
    for rango in ws.merged_cells.ranges:
        if rango.min_row <= fila <= rango.max_row and rango.min_col <= columna <= rango.max_col:
            # El grupo se identifica por su extensión vertical. Cartones y CBM suelen
            # ocupar columnas distintas pero deben compartir exactamente esas filas.
            return f"{ws.title}:{rango.min_row}-{rango.max_row}"
    return None


def extraer_filas(archivo, decisiones):
    libro = load_workbook(archivo, data_only=True, read_only=False)
    resultado = []
    for ws in libro.worksheets:
        decision = decisiones.get(ws.title, {})
        if not decision.get("incluir", False):
            continue
        fila_header, mapa = _mapear_columnas(ws)
        tipo = decision.get("tipo")
        estado = decision.get("estado") or ESTADOS.get(normalizar(ws.title))
        if not fila_header or tipo not in {"packing_list", "invoice", "cotizacion_interna", "estado"}:
            raise ValueError(f"La pestaña '{ws.title}' necesita un tipo válido.")
        for fila in range(fila_header + 1, ws.max_row + 1):
            codigo = str(_valor(ws, fila, mapa, "codigo") or "").strip()
            if not CODIGO_RE.match(codigo):
                continue
            grupo_carton = _grupo_fusionado(ws, fila, mapa.get("cartones"))
            grupo_cbm = _grupo_fusionado(ws, fila, mapa.get("cbm"))
            incompatible = grupo_carton and grupo_cbm and grupo_carton != grupo_cbm
            resultado.append({
                "pestana_origen": ws.title, "numero_fila_origen": fila, "tipo_fuente": tipo,
                "codigo_item_excel": codigo, "descripcion": _valor(ws, fila, mapa, "descripcion"),
                "cantidad": _decimal(_valor(ws, fila, mapa, "cantidad")),
                "unidad_texto": _valor(ws, fila, mapa, "unidad"),
                "cartones": _decimal(_valor(ws, fila, mapa, "cartones")),
                "cbm_total": _decimal(_valor(ws, fila, mapa, "cbm")),
                "precio_fob_usd": _decimal(_valor(ws, fila, mapa, "fob")),
                "precio_unitario_rmb": _decimal(_valor(ws, fila, mapa, "rmb")),
                "proveedor_texto": _valor(ws, fila, mapa, "proveedor"),
                "estado_cumplimiento_detectado": estado if tipo == "estado" else ("embarcada" if tipo in {"packing_list", "invoice"} else None),
                "grupo_carton_id_temporal": grupo_carton or grupo_cbm,
                "motivo_revision": "Los rangos combinados de cartones y CBM no coinciden." if incompatible else None,
            })
    return resultado
