"""
Script de inicialización: crea el primer Administrador del sistema.

Este script se ejecuta directamente en el servidor durante el despliegue
(no a través del flujo normal de activación por correo).
Está documentado en el manual técnico como procedimiento de puesta en marcha.

Uso:
    python scripts/populate_security.py

El script también crea:
- Los roles fijos del sistema (ADMINISTRADOR, ENCARGADO y AUXILIAR)
- La política de seguridad por defecto (fila única)
- Los permisos base del módulo de seguridad

IMPORTANTE: Ejecutar una sola vez durante el despliegue inicial.
"""

import os
import sys
import django

# Agregar el directorio raíz al path de Python
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

# Configurar Django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

# ── Imports post-setup ────────────────────────────────────────────────────────
from apps.security.infrastructure.models import (
    ModeloRol, ModeloUsuario,
    ModeloPoliticaSeguridad, ModeloPermiso,
)
from apps.security.domain.constants import (
    NombreRol, TipoPermiso,
)


def crear_roles():
    """Crea los roles fijos del sistema si no existen."""
    print("\n[1/5] Creando roles del sistema...")
    rol_admin, creado = ModeloRol.objects.get_or_create(
        nombre_rol=NombreRol.ADMINISTRADOR.value,
        defaults={"descripcion": "Acceso total al sistema. Gestiona usuarios, roles y configuración."},
    )
    if creado:
        print(f"  ✓ Rol '{NombreRol.ADMINISTRADOR.value}' creado.")
    else:
        print(f"  - Rol '{NombreRol.ADMINISTRADOR.value}' ya existe.")

    rol_encargado, creado = ModeloRol.objects.get_or_create(
        nombre_rol=NombreRol.ENCARGADO.value,
        defaults={"descripcion": "Acceso operativo al sistema. Gestiona las operaciones del día a día."},
    )
    if creado:
        print(f"  ✓ Rol '{NombreRol.ENCARGADO.value}' creado.")
    else:
        print(f"  - Rol '{NombreRol.ENCARGADO.value}' ya existe.")

    rol_auxiliar, creado = ModeloRol.objects.get_or_create(
        nombre_rol=NombreRol.AUXILIAR.value,
        defaults={"descripcion": "Apoyo en pedidos, inventario y tareas operativas."},
    )
    if creado:
        print(f"  ✓ Rol '{NombreRol.AUXILIAR.value}' creado.")
    else:
        print(f"  - Rol '{NombreRol.AUXILIAR.value}' ya existe.")

    return rol_admin, rol_encargado, rol_auxiliar


def crear_politica_defecto():
    """Crea la política de seguridad por defecto si no existe."""
    print("\n[2/5] Creando política de seguridad por defecto...")
    if ModeloPoliticaSeguridad.objects.exists():
        print("  - Política de seguridad ya existe.")
        return

    ModeloPoliticaSeguridad.objects.create(
        max_intentos_login=5,
        duracion_bloqueo_min=30,
        longitud_min_password=8,
        vigencia_otp_min=10,
        max_intentos_otp=5,
        max_sesiones_activas=3,
        tiempo_inactividad_min=60,
        tiempo_expiracion_access_token=15,
        tiempo_expiracion_refresh_token=7,
        tiempo_expiracion_refresh_token_recordarme=30,
    )
    print("  ✓ Política de seguridad creada con valores por defecto.")


def crear_permisos_base():
    """Crea los permisos base del módulo de seguridad."""
    print("\n[3/5] Creando permisos base...")
    permisos = [
        ("ver_usuarios", "seguridad", TipoPermiso.LECTURA.value),
        ("gestionar_usuarios", "seguridad", TipoPermiso.ESCRITURA.value),
        ("admin_seguridad", "seguridad", TipoPermiso.ADMIN.value),
        ("ver_auditoria", "auditoria", TipoPermiso.LECTURA.value),
        ("ver_politica", "politica", TipoPermiso.LECTURA.value),
        ("editar_politica", "politica", TipoPermiso.ESCRITURA.value),
    ]
    for nombre, recurso, tipo in permisos:
        permiso, creado = ModeloPermiso.objects.get_or_create(
            nombre_permiso=nombre,
            defaults={"recurso": recurso, "tipo_permiso": tipo},
        )
        if creado:
            print(f"  ✓ Permiso '{nombre}' creado.")
        else:
            print(f"  - Permiso '{nombre}' ya existe.")


def crear_primer_administrador(rol_admin):
    """Delega la creación al comando interactivo, transaccional y auditable."""
    print("\n[4/5] Creando el primer Administrador...")

    if ModeloUsuario.objects.filter(id_rol=rol_admin).exists():
        print("  - Ya existe al menos un Administrador. Omitiendo.")
        return

    from django.core.management import call_command
    call_command("crear_administrador")


def verificar_migraciones():
    """Verifica que las migraciones estén aplicadas."""
    print("\n[5/5] Verificando migraciones...")
    from django.db import connection
    tablas = connection.introspection.table_names()
    tablas_requeridas = [
        "rol", "usuario", "credencial", "historial_password",
        "otp_codigo", "token_sesion", "permiso", "rol_permiso",
        "politica_seguridad", "auditoria_acceso",
    ]
    faltantes = [t for t in tablas_requeridas if t not in tablas]
    if faltantes:
        print(f"\n  ✗ ERROR: Las siguientes tablas no existen: {faltantes}")
        print("  Ejecuta primero: python manage.py migrate")
        sys.exit(1)
    print("  ✓ Todas las tablas del módulo existen.")


if __name__ == "__main__":
    print("=" * 60)
    print("  IMPORCON S.R.L. — Inicialización del módulo de seguridad")
    print("=" * 60)

    verificar_migraciones()
    rol_admin, rol_encargado, rol_auxiliar = crear_roles()
    crear_politica_defecto()
    crear_permisos_base()
    crear_primer_administrador(rol_admin)

    print("\n" + "=" * 60)
    print("  Inicialización completada exitosamente.")
    print("=" * 60)
