import hashlib

from django.db import migrations


def hashear_codigos_existentes(apps, schema_editor):
    OTP = apps.get_model("security", "ModeloOTPCodigo")
    for registro in OTP.objects.all().only("pk", "codigo").iterator():
        registro.codigo = hashlib.sha256(registro.codigo.encode("utf-8")).hexdigest()
        registro.save(update_fields=["codigo"])


class Migration(migrations.Migration):
    dependencies = [("security", "0008_modelotokensesion_fecha_revocacion_and_more")]

    operations = [
        migrations.RunPython(hashear_codigos_existentes, migrations.RunPython.noop),
    ]
