"""Mensagens e notas da moderação: só inclusão, também no próprio banco (SQLite)."""
from django.db import migrations

TABLES = ("review_message", "review_moderatornote")


def create_triggers(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    for table in TABLES:
        for op in ("UPDATE", "DELETE"):
            schema_editor.execute(
                f"CREATE TRIGGER {table}_no_{op.lower()} BEFORE {op} ON {table} "
                f"BEGIN SELECT RAISE(ABORT, '{table} é somente inclusão'); END;"
            )


def drop_triggers(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    for table in TABLES:
        for op in ("update", "delete"):
            schema_editor.execute(f"DROP TRIGGER IF EXISTS {table}_no_{op}")


class Migration(migrations.Migration):
    dependencies = [("review", "0006_chat_and_notes")]
    operations = [migrations.RunPython(create_triggers, drop_triggers)]
