"""Gatilhos que tornam auditoria e revisões imutáveis no próprio banco.

O bloqueio em Model.save()/delete() não cobre QuerySet.update()/delete() nem
SQL direto; os gatilhos cobrem. Só são criados no SQLite (banco do projeto).
"""
from django.db import migrations

TABLES = ("review_auditevent", "review_evaluationrevision")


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
    dependencies = [("review", "0001_initial")]
    operations = [migrations.RunPython(create_triggers, drop_triggers)]
