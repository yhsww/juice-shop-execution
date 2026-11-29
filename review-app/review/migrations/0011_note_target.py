"""Notas da moderação presas a uma evidência (captura ou chamada de API).

Adicionar a coluna recria a tabela no SQLite e descarta os gatilhos de
"só inclusão"; por isso eles são recriados logo em seguida.
"""
from django.db import migrations, models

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
    dependencies = [("review", "0010_restore_note_triggers")]
    operations = [
        migrations.AddField(model_name="moderatornote", name="target",
                            field=models.CharField(blank=True, default="", max_length=20)),
        migrations.RunPython(create_triggers, migrations.RunPython.noop),
    ]
