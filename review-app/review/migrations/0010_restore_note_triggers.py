"""Recria os gatilhos de "só inclusão" das notas da moderação.

A 0009 adicionou uma coluna; no SQLite isso recria a tabela e descarta os
gatilhos criados na 0007. Esta migração os restaura.
"""
from django.db import migrations

TABLE = "review_moderatornote"


def create_triggers(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    for op in ("UPDATE", "DELETE"):
        schema_editor.execute(
            f"CREATE TRIGGER IF NOT EXISTS {TABLE}_no_{op.lower()} BEFORE {op} ON {TABLE} "
            f"BEGIN SELECT RAISE(ABORT, '{TABLE} é somente inclusão'); END;"
        )


class Migration(migrations.Migration):
    dependencies = [("review", "0009_note_step")]
    operations = [migrations.RunPython(create_triggers, migrations.RunPython.noop)]
