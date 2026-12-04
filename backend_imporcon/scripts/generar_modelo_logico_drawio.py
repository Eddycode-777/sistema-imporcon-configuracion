"""Genera el modelo lógico multipágina de IMPORCON en formato draw.io.

El archivo se deriva de los modelos Django vigentes para evitar que la
documentación se separe del esquema realmente implementado.
"""

from __future__ import annotations

import html
import os
import sys
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET


BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

import django  # noqa: E402

django.setup()

from django.apps import apps  # noqa: E402
from django.db import models  # noqa: E402


BUSINESS_APPS = (
    "security",
    "notifications",
    "supply",
    "catalog",
    "inventory",
    "clients",
    "sales",
    "forecasting",
)

PAGE_GROUPS = (
    (
        "Seguridad, catálogo e inventario",
        ("security", "notifications", "catalog", "inventory"),
    ),
    ("Abastecimiento y análisis predictivo", ("supply", "forecasting")),
    ("Clientes, ventas y cobros", ("clients", "sales")),
)

SUMMARY_GENERAL_TABLES = (
    "rol",
    "usuario",
    "agente_compra",
    "proveedor",
    "familia_predictiva",
    "ejecucion_predictiva",
    "categoria",
    "producto",
    "pedido",
    "linea_pedido",
    "solicitud_cotizacion",
    "contenedor",
    "presentacion_producto",
    "codigo_presentacion",
    "catalogacion_linea",
    "recepcion_contenedor",
    "incidencia_recepcion",
    "ingreso_catalogo",
    "ubicacion_inventario",
    "configuracion_inventario",
    "operacion_inventario",
    "movimiento_inventario",
    "caso_inventario",
    "planificacion_compra_predictiva",
    "cliente",
    "pedido_venta",
    "venta",
    "pago_venta",
)

MODULE_LABELS = {
    "security": "SEGURIDAD",
    "notifications": "NOTIFICACIONES",
    "supply": "ABASTECIMIENTO",
    "catalog": "CATÁLOGO",
    "inventory": "INVENTARIO",
    "clients": "CLIENTES",
    "sales": "VENTAS Y COBROS",
    "forecasting": "ANÁLISIS PREDICTIVO",
}


def logical_type(field: models.Field) -> str:
    if field.is_relation:
        return "ID"
    internal = field.get_internal_type()
    if internal in {"AutoField", "BigAutoField", "SmallAutoField"}:
        return "ID"
    if internal in {
        "IntegerField",
        "BigIntegerField",
        "SmallIntegerField",
        "PositiveIntegerField",
        "PositiveBigIntegerField",
        "PositiveSmallIntegerField",
    }:
        return "ENTERO"
    if internal in {"DecimalField", "FloatField"}:
        return "DECIMAL"
    if internal in {"BooleanField", "NullBooleanField"}:
        return "BOOLEANO"
    if internal == "DateField":
        return "FECHA"
    if internal == "DateTimeField":
        return "FECHA_HORA"
    if internal == "TimeField":
        return "HORA"
    if internal == "JSONField":
        return "JSON"
    if internal == "UUIDField":
        return "UUID"
    if internal == "BinaryField":
        return "BINARIO"
    return "TEXTO"


def concrete_fields(model: type[models.Model]) -> list[models.Field]:
    return [field for field in model._meta.fields if field.concrete]


def field_prefix(field: models.Field) -> str:
    marks: list[str] = []
    if field.primary_key:
        marks.append("PK")
    if field.is_relation:
        marks.append("FK")
    return ", ".join(marks)


def ordered_fields(model: type[models.Model]) -> list[models.Field]:
    """Orden visual del ejemplo: PK, atributos y finalmente FK."""
    fields = concrete_fields(model)
    primary = [field for field in fields if field.primary_key]
    attributes = [
        field for field in fields if not field.primary_key and not field.is_relation
    ]
    foreign = [
        field for field in fields if field.is_relation and not field.primary_key
    ]
    return primary + attributes + foreign


def table_markup(title: str, fields: list[models.Field], font_size: int) -> str:
    rows = []
    for field in fields:
        key = html.escape(field_prefix(field))
        column = html.escape(field.column)
        rows.append(
            '<tr>'
            f'<td style="padding:1px 2px;text-align:center;vertical-align:top;'
            f'font-size:{font_size}px;font-weight:bold;">{key}</td>'
            f'<td style="border-left:1px solid #999;padding:1px 3px;text-align:left;'
            f'vertical-align:top;font-size:{font_size}px;">{column}</td>'
            '</tr>'
        )
    return (
        '<table style="width:100%;height:100%;border-collapse:collapse;'
        'table-layout:fixed;margin:0;">'
        '<colgroup><col style="width:34px;"><col></colgroup>'
        '<tr><td colspan="2" style="border-bottom:1px solid #000;padding:4px 6px;'
        f'text-align:center;font-weight:bold;vertical-align:middle;">{html.escape(title)}</td></tr>'
        + ''.join(rows)
        + '</table>'
    )


def table_html(model: type[models.Model]) -> str:
    return table_markup(model._meta.db_table, ordered_fields(model), 8)


def summary_fields(model: type[models.Model]) -> list[models.Field]:
    """Conserva todas las claves y hasta tres atributos descriptivos."""
    fields = concrete_fields(model)
    keys = [
        field
        for field in fields
        if field.primary_key or field.is_relation or field.unique
    ]
    descriptive = [
        field
        for field in fields
        if field not in keys
        and field.name
        not in {
            "creado_en",
            "actualizado_en",
            "fecha_creacion",
            "fecha_actualizacion",
        }
    ][:3]
    selected = keys + descriptive
    return [field for field in fields if field in selected]


def summary_table_html(model: type[models.Model]) -> str:
    fields = summary_fields(model)
    primary = [field for field in fields if field.primary_key]
    attributes = [
        field for field in fields if not field.primary_key and not field.is_relation
    ]
    foreign = [
        field for field in fields if field.is_relation and not field.primary_key
    ]
    return table_markup(model._meta.db_table, primary + attributes + foreign, 9)


def external_table_html(model: type[models.Model]) -> str:
    primary = [field for field in concrete_fields(model) if field.primary_key]
    return table_markup(model._meta.db_table, primary, 8)


def add_cell(
    root: ET.Element,
    cell_id: str,
    value: str,
    style: str,
    x: float,
    y: float,
    width: float,
    height: float,
) -> ET.Element:
    cell = ET.SubElement(
        root,
        "mxCell",
        {"id": cell_id, "value": value, "style": style, "vertex": "1", "parent": "1"},
    )
    ET.SubElement(
        cell,
        "mxGeometry",
        {"x": str(x), "y": str(y), "width": str(width), "height": str(height), "as": "geometry"},
    )
    return cell


def add_edge(
    root: ET.Element,
    edge_id: str,
    source: str,
    target: str,
    value: str,
    start_arrow: str,
    end_arrow: str,
    dashed: bool = False,
) -> None:
    style = (
        "edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;"
        "html=1;strokeColor=#000000;strokeWidth=1;"
        f"startArrow={start_arrow};startFill=0;endArrow={end_arrow};endFill=0;"
        "fontSize=9;labelBackgroundColor=#FFFFFF;"
    )
    if dashed:
        style += "dashed=1;dashPattern=6 4;"
    edge = ET.SubElement(
        root,
        "mxCell",
        {
            "id": edge_id,
            "value": value,
            "style": style,
            "edge": "1",
            "parent": "1",
            "source": source,
            "target": target,
        },
    )
    ET.SubElement(edge, "mxGeometry", {"relative": "1", "as": "geometry"})


def new_graph(page_width: int, page_height: int) -> tuple[ET.Element, ET.Element]:
    graph = ET.Element(
        "mxGraphModel",
        {
            "dx": str(page_width),
            "dy": str(page_height),
            "grid": "1",
            "gridSize": "10",
            "guides": "1",
            "tooltips": "1",
            "connect": "1",
            "arrows": "1",
            "fold": "1",
            "page": "1",
            "pageScale": "1",
            "pageWidth": str(page_width),
            "pageHeight": str(page_height),
            "math": "0",
            "shadow": "0",
            "background": "#FFFFFF",
        },
    )
    root = ET.SubElement(graph, "root")
    ET.SubElement(root, "mxCell", {"id": "0"})
    ET.SubElement(root, "mxCell", {"id": "1", "parent": "0"})
    return graph, root


def all_business_models() -> list[type[models.Model]]:
    return [
        model
        for model in apps.get_models()
        if model._meta.app_label in BUSINESS_APPS
    ]


def model_dimensions(model: type[models.Model]) -> tuple[int, int]:
    field_count = len(concrete_fields(model))
    return 270, max(72, 30 + field_count * 14)


def add_title(root: ET.Element, title: str, subtitle: str, width: int) -> None:
    add_cell(
        root,
        "title",
        title,
        "text;html=1;align=center;verticalAlign=middle;fontSize=22;fontStyle=1;fontColor=#000000;",
        200,
        20,
        width - 400,
        35,
    )
    add_cell(
        root,
        "subtitle",
        subtitle,
        "text;html=1;align=center;verticalAlign=middle;fontSize=11;fontColor=#555555;",
        250,
        58,
        width - 500,
        25,
    )


def build_summary_page(
    title: str,
    selected_table_names: tuple[str, ...],
    all_models: list[type[models.Model]],
) -> ET.Element:
    models_by_table = {model._meta.db_table: model for model in all_models}
    selected_models = [
        models_by_table[table_name]
        for table_name in selected_table_names
        if table_name in models_by_table
    ]
    selected_set = set(selected_models)

    # La vista general no repite tablas externas: esas relaciones se desarrollan
    # completamente en los anexos. Así se conserva la legibilidad en Word.
    external_models: list[type[models.Model]] = []

    columns = 6
    box_width = 300
    gap_x = 45
    left = 45
    top = 125
    positions: dict[type[models.Model], tuple[int, int, int, int]] = {}
    y = top
    for row_start in range(0, len(selected_models), columns):
        row_models = selected_models[row_start : row_start + columns]
        heights = [max(72, 30 + len(summary_fields(model)) * 14) for model in row_models]
        row_height = max(heights)
        for col, model in enumerate(row_models):
            height = max(72, 30 + len(summary_fields(model)) * 14)
            positions[model] = (left + col * (box_width + gap_x), y, box_width, height)
        y += row_height + 70

    external_y = y + 20
    for index, model in enumerate(external_models):
        col = index % 6
        row = index // 6
        positions[model] = (
            left + col * (box_width + gap_x),
            external_y + row * 105,
            box_width,
            65,
        )

    page_width = 2100
    page_height = max(1400, external_y + ((len(external_models) + 5) // 6) * 105 + 150)
    graph, root = new_graph(page_width, page_height)
    add_title(
        root,
        title,
        "Vista integrada para el cuerpo del documento · PK, FK y atributos esenciales",
        page_width,
    )

    edge_index = 0
    for model in selected_models:
        for field in concrete_fields(model):
            if not field.is_relation:
                continue
            related = field.remote_field.model
            if related not in positions:
                continue
            # Las FK de auditoría y responsables se conservan como columnas,
            # pero sus líneas se detallan en los anexos correspondientes.
            if (
                related._meta.db_table == "usuario"
                and model._meta.db_table != "usuario"
            ):
                continue
            edge_index += 1
            if field.one_to_one:
                end_arrow = "ERzeroToOne"
                cardinality = "1 : 0..1"
            else:
                end_arrow = "ERzeroToMany"
                cardinality = "1 : 0..N"
            start_arrow = "ERzeroToOne" if field.null else "ERone"
            add_edge(
                root,
                f"summary_edge_{edge_index}",
                f"table_{related._meta.db_table}",
                f"table_{model._meta.db_table}",
                "",
                start_arrow,
                end_arrow,
                dashed=related not in selected_set,
            )

    table_style = (
        "rounded=0;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacing=0;"
        "overflow=hidden;fillColor=#FFFFFF;strokeColor=#000000;strokeWidth=1;fontColor=#000000;"
    )
    external_style = (
        "rounded=0;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacing=0;"
        "overflow=hidden;fillColor=#FFFFFF;strokeColor=#777777;strokeWidth=1;dashed=1;fontColor=#555555;"
    )
    for model in selected_models:
        x, cell_y, width, height = positions[model]
        add_cell(
            root,
            f"table_{model._meta.db_table}",
            summary_table_html(model),
            table_style,
            x,
            cell_y,
            width,
            height,
        )
    for model in external_models:
        x, cell_y, width, height = positions[model]
        add_cell(
            root,
            f"table_{model._meta.db_table}",
            external_table_html(model),
            external_style,
            x,
            cell_y,
            width,
            height,
        )

    add_cell(
        root,
        "summary_note",
        "<b>Alcance:</b> vista general del modelo lógico. Las tablas asociativas, historiales, documentos, sesiones, staging y trazabilidad completa se presentan en los anexos del mismo archivo.",
        "rounded=0;whiteSpace=wrap;html=1;align=left;verticalAlign=top;fillColor=#FFFFFF;strokeColor=#000000;fontSize=10;spacing=8;",
        55,
        page_height - 105,
        page_width - 110,
        58,
    )
    return graph


def build_overview(models_by_app: dict[str, list[type[models.Model]]]) -> ET.Element:
    width, height = 2600, 1550
    graph, root = new_graph(width, height)
    add_title(
        root,
        "MODELO LÓGICO DE DATOS — IMPORCON S.R.L.",
        "Vista general por módulos · 78 tablas de negocio · detalle en las páginas siguientes",
        width,
    )

    positions = {
        "security": (60, 140),
        "notifications": (60, 620),
        "supply": (620, 140),
        "catalog": (1240, 140),
        "inventory": (1860, 140),
        "clients": (60, 950),
        "sales": (620, 950),
        "forecasting": (1710, 950),
    }
    widths = {
        "security": 470,
        "notifications": 470,
        "supply": 540,
        "catalog": 540,
        "inventory": 540,
        "clients": 470,
        "sales": 980,
        "forecasting": 740,
    }

    module_ids: dict[str, str] = {}
    for app_label in BUSINESS_APPS:
        module_id = f"module_{app_label}"
        module_ids[app_label] = module_id
        module_models = models_by_app[app_label]
        table_list = "<br>".join(html.escape(model._meta.db_table) for model in module_models)
        box_height = max(115, 58 + len(module_models) * 17)
        x, y = positions[app_label]
        value = (
            '<table style="width:100%;height:100%;border-collapse:collapse;table-layout:fixed;margin:0;">'
            f'<tr><td style="border-bottom:1px solid #000;padding:7px 9px;text-align:left;font-weight:bold;">{MODULE_LABELS[app_label]}</td></tr>'
            f'<tr><td style="padding:8px 9px;text-align:left;vertical-align:top;font-size:10px;">{table_list}</td></tr>'
            '</table>'
        )
        add_cell(
            root,
            module_id,
            value,
            "rounded=0;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacing=0;overflow=hidden;fillColor=#FFFFFF;strokeColor=#000000;strokeWidth=1;",
            x,
            y,
            widths[app_label],
            box_height,
        )

    overview_edges = (
        ("security", "notifications", "usuario 1:N notificación"),
        ("security", "supply", "responsables y auditoría"),
        ("security", "catalog", "responsables y auditoría"),
        ("security", "inventory", "responsables y auditoría"),
        ("security", "clients", "responsables y auditoría"),
        ("security", "sales", "responsables y auditoría"),
        ("security", "forecasting", "creación de planificación"),
        ("supply", "catalog", "línea → catalogación"),
        ("catalog", "inventory", "ingreso → operación"),
        ("clients", "sales", "cliente → pedido/venta/pago"),
        ("catalog", "sales", "producto/presentación"),
        ("inventory", "sales", "salida de inventario"),
        ("forecasting", "catalog", "familias y productos"),
        ("forecasting", "supply", "planificación → pedido"),
    )
    for index, (source, target, label) in enumerate(overview_edges, 1):
        add_edge(
            root,
            f"overview_edge_{index}",
            module_ids[source],
            module_ids[target],
            label,
            "none",
            "open",
            dashed="responsables" in label or "creación" in label,
        )

    add_cell(
        root,
        "overview_note",
        "<b>Alcance lógico</b><br>Se incluyen tablas del negocio, PK, FK, unicidad y tipos lógicos. "
        "Se excluyen tablas auth_*, django_*, índices y tipos PostgreSQL específicos, que corresponden al modelo físico.",
        "rounded=0;whiteSpace=wrap;html=1;align=left;verticalAlign=top;fillColor=#FFFFFF;strokeColor=#000000;fontSize=11;spacing=8;",
        1710,
        1300,
        740,
        90,
    )
    return graph


def build_module_page(
    page_name: str,
    app_labels: tuple[str, ...],
    all_models: list[type[models.Model]],
) -> ET.Element:
    page_models = [model for model in all_models if model._meta.app_label in app_labels]
    model_set = set(page_models)
    external_models: list[type[models.Model]] = []
    seen_external: set[type[models.Model]] = set()

    for model in page_models:
        for field in concrete_fields(model):
            if not field.is_relation:
                continue
            related = field.remote_field.model
            if related in all_models and related not in model_set and related not in seen_external:
                seen_external.add(related)
                external_models.append(related)

    count = len(page_models)
    columns = 7 if count >= 20 else 6 if count >= 14 else 5 if count >= 9 else 4
    box_width = 270
    gap_x = 40
    left = 40
    top = 135
    positions: dict[type[models.Model], tuple[int, int, int, int]] = {}
    y = top
    for row_start in range(0, count, columns):
        row_models = page_models[row_start : row_start + columns]
        row_height = max(model_dimensions(model)[1] for model in row_models)
        for col, model in enumerate(row_models):
            width, height = model_dimensions(model)
            positions[model] = (left + col * (box_width + gap_x), y, width, height)
        y += row_height + 85

    external_y = y + 30
    for index, model in enumerate(external_models):
        col = index % columns
        row = index // columns
        positions[model] = (left + col * (box_width + gap_x), external_y + row * 105, box_width, 65)

    page_width = max(1900, left * 2 + columns * box_width + (columns - 1) * gap_x)
    external_rows = (len(external_models) + columns - 1) // columns
    page_height = max(1350, external_y + external_rows * 105 + 150)
    graph, root = new_graph(page_width, page_height)
    add_title(
        root,
        f"MODELO LÓGICO — {page_name.upper()}",
        "PK = clave primaria · FK = clave foránea · relaciones normalizadas",
        page_width,
    )

    # Las aristas se agregan antes de las tablas para quedar visualmente detrás.
    edge_index = 0
    for model in page_models:
        for field in concrete_fields(model):
            if not field.is_relation:
                continue
            related = field.remote_field.model
            if related not in positions:
                continue
            edge_index += 1
            if field.one_to_one:
                end_arrow = "ERzeroToOne"
                cardinality = "1 : 0..1"
            else:
                end_arrow = "ERzeroToMany"
                cardinality = "1 : 0..N"
            start_arrow = "ERzeroToOne" if field.null else "ERone"
            add_edge(
                root,
                f"edge_{edge_index}",
                f"table_{related._meta.db_table}",
                f"table_{model._meta.db_table}",
                "",
                start_arrow,
                end_arrow,
                dashed=related not in model_set,
            )

    table_style = (
        "rounded=0;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacing=0;"
        "overflow=hidden;fillColor=#FFFFFF;strokeColor=#000000;strokeWidth=1;fontColor=#000000;"
    )
    external_style = (
        "rounded=0;whiteSpace=wrap;html=1;verticalAlign=top;align=left;spacing=0;"
        "overflow=hidden;fillColor=#FFFFFF;strokeColor=#777777;strokeWidth=1;dashed=1;fontColor=#555555;"
    )
    for model in page_models:
        x, cell_y, width, height = positions[model]
        add_cell(
            root,
            f"table_{model._meta.db_table}",
            table_html(model),
            table_style,
            x,
            cell_y,
            width,
            height,
        )
    for model in external_models:
        x, cell_y, width, height = positions[model]
        add_cell(
            root,
            f"table_{model._meta.db_table}",
            external_table_html(model),
            external_style,
            x,
            cell_y,
            width,
            height,
        )

    add_cell(
        root,
        "page_note",
        "Las cajas discontinuas representan tablas detalladas en otra pestaña. Los tipos de datos, longitudes, índices, valores predeterminados y restricciones SQL pertenecen al modelo físico.",
        "rounded=0;whiteSpace=wrap;html=1;align=left;verticalAlign=top;fillColor=#FFFFFF;strokeColor=#000000;fontSize=10;spacing=7;",
        50,
        page_height - 105,
        page_width - 100,
        55,
    )
    return graph


def indent_xml(element: ET.Element, level: int = 0) -> None:
    indentation = "\n" + "  " * level
    if len(element):
        if not element.text or not element.text.strip():
            element.text = indentation + "  "
        for child in element:
            indent_xml(child, level + 1)
        if not child.tail or not child.tail.strip():
            child.tail = indentation
    if level and (not element.tail or not element.tail.strip()):
        element.tail = indentation


def main() -> None:
    all_models = all_business_models()
    models_by_app: dict[str, list[type[models.Model]]] = defaultdict(list)
    for model in all_models:
        models_by_app[model._meta.app_label].append(model)

    mxfile = ET.Element(
        "mxfile",
        {
            "host": "app.diagrams.net",
            "modified": "2026-11-17T14:00:00.000Z",
            "agent": "Codex",
            "version": "32.6.10",
            "type": "device",
        },
    )

    overview = ET.SubElement(mxfile, "diagram", {"id": "logico-general", "name": "00 - Vista general"})
    overview.append(build_overview(models_by_app))

    for index, (page_name, app_labels) in enumerate(PAGE_GROUPS, 1):
        diagram = ET.SubElement(
            mxfile,
            "diagram",
            {"id": f"logico-{index}", "name": f"{index:02d} - {page_name}"},
        )
        diagram.append(build_module_page(page_name, app_labels, all_models))

    indent_xml(mxfile)
    output = BASE_DIR / "docs" / "diagramas" / "modelo_logico_imporcon.drawio"
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(mxfile).write(output, encoding="utf-8", xml_declaration=False)
    print(f"Generado: {output}")
    print(f"Tablas de negocio incluidas: {len(all_models)}")
    print(f"Páginas: {1 + len(PAGE_GROUPS)}")

    document_file = ET.Element(
        "mxfile",
        {
            "host": "app.diagrams.net",
            "modified": "2026-11-17T15:00:00.000Z",
            "agent": "Codex",
            "version": "32.6.10",
            "type": "device",
        },
    )
    general = ET.SubElement(
        document_file,
        "diagram",
        {"id": "doc-general", "name": "DOC - Vista lógica general"},
    )
    general.append(
        build_summary_page(
            "VISTA GENERAL DEL MODELO LÓGICO — IMPORCON S.R.L.",
            SUMMARY_GENERAL_TABLES,
            all_models,
        )
    )

    annex_letters = "ABC"
    for index, (page_name, app_labels) in enumerate(PAGE_GROUPS):
        letter = annex_letters[index]
        diagram = ET.SubElement(
            document_file,
            "diagram",
            {"id": f"anexo-{letter.lower()}", "name": f"ANEXO {letter} - {page_name}"},
        )
        diagram.append(build_module_page(page_name, app_labels, all_models))

    indent_xml(document_file)
    document_output = (
        BASE_DIR
        / "docs"
        / "diagramas"
        / "modelo_logico_imporcon_documento_y_anexos.drawio"
    )
    ET.ElementTree(document_file).write(
        document_output,
        encoding="utf-8",
        xml_declaration=False,
    )
    print(f"Generado: {document_output}")
    print(f"Páginas para documento: 1")
    print(f"Páginas para anexos: {len(PAGE_GROUPS)}")


if __name__ == "__main__":
    main()
