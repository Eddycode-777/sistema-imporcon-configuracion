"""Exporta las tablas de negocio vigentes para generar el modelo físico Word."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

import django  # noqa: E402

django.setup()

from django.apps import apps  # noqa: E402
from django.db import connection  # noqa: E402


MODULES = (
    ("Seguridad", ("security",)),
    ("Notificaciones", ("notifications",)),
    ("Abastecimiento", ("supply",)),
    ("Catálogo y catalogación", ("catalog",)),
    ("Inventario", ("inventory",)),
    ("Clientes", ("clients",)),
    ("Ventas y cobros", ("sales",)),
    ("Análisis predictivo", ("forecasting",)),
)


def split_db_type(db_type: str) -> tuple[str, str]:
    match = re.fullmatch(r"(.+?)\((.+)\)", db_type.strip())
    if not match:
        return db_type, "—"
    base_type, size = match.groups()
    return base_type.strip(), size.strip()


def key_marker(field) -> str:
    is_fk = bool(field.is_relation)
    if field.primary_key and is_fk:
        return "PK/FK"
    if field.primary_key:
        return "PK"
    if is_fk:
        return "FK"
    return ""


def main() -> None:
    business_labels = {label for _, labels in MODULES for label in labels}
    models = [
        model
        for model in apps.get_models()
        if model._meta.app_label in business_labels
    ]
    by_label: dict[str, list] = {}
    for model in models:
        by_label.setdefault(model._meta.app_label, []).append(model)

    result = {
        "title": "Modelo físico de la base de datos IMPORCON SRL",
        "table_count": len(models),
        "modules": [],
    }
    for module_name, labels in MODULES:
        module_tables = []
        module_relationships = []
        for label in labels:
            for model in by_label.get(label, []):
                columns = []
                for field in model._meta.fields:
                    if not field.concrete:
                        continue
                    db_type = field.db_type(connection) or field.get_internal_type()
                    data_type, length = split_db_type(db_type)
                    columns.append(
                        {
                            "key": key_marker(field),
                            "column": field.column,
                            "data_type": data_type,
                            "length": length,
                            "null": "Sí" if field.null else "No",
                        }
                    )
                    if field.is_relation:
                        related_model = field.remote_field.model
                        if field.one_to_one:
                            cardinality = "0..1:1" if field.null else "1:1"
                        else:
                            cardinality = "N:0..1" if field.null else "N:1"
                        module_relationships.append(
                            {
                                "source_table": model._meta.db_table,
                                "source_column": field.column,
                                "target_table": related_model._meta.db_table,
                                "target_column": field.target_field.column,
                                "cardinality": cardinality,
                            }
                        )
                module_tables.append(
                    {
                        "name": model._meta.db_table,
                        "columns": columns,
                    }
                )
        result["modules"].append(
            {
                "name": module_name,
                "tables": module_tables,
                "relationships": module_relationships,
            }
        )

    output = BASE_DIR / "tmp" / "modelo_fisico_imporcon.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(output)
    print(f"Tablas: {len(models)}")


if __name__ == "__main__":
    main()
