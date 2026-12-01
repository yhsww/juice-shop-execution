"""Copia o banco SQLite com segurança, mesmo com o site no ar, e confere a cópia.

Uso: python manage.py backup_db [--dir PASTA] [--keep 30]

A cópia só recebe o nome final depois de conferida (integridade, chaves
estrangeiras e gatilhos da auditoria). Guarda as mais recentes e remove as demais.
"""
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

NAME = re.compile(r"^db-\d{8}-\d{6}-\d{6}\.sqlite3$")


def triggers(connection) -> list[tuple]:
    return connection.execute("select name, sql from sqlite_master where type = 'trigger' order by name").fetchall()


def problem(copy: Path, expected_triggers: list[tuple]) -> str:
    """Motivo para recusar a cópia, ou texto vazio se ela está boa."""
    try:
        with closing(sqlite3.connect(copy)) as connection:
            if connection.execute("pragma integrity_check").fetchall() != [("ok",)]:
                return "a verificação de integridade falhou"
            if connection.execute("pragma foreign_key_check").fetchone():
                return "há registros apontando para outros que não existem"
            if not expected_triggers or triggers(connection) != expected_triggers:
                return "faltam os gatilhos que protegem a auditoria"
    except sqlite3.DatabaseError as error:
        return f"o arquivo não é um banco válido ({error})"
    return ""


class Command(BaseCommand):
    help = "Faz uma cópia conferida do banco de dados e mantém as mais recentes."

    def add_arguments(self, parser):
        parser.add_argument("--dir", default=settings.REVIEW_BACKUP_DIR, help="pasta das cópias")
        parser.add_argument("--keep", type=int, default=30, help="quantas cópias manter (padrão: 30)")

    def handle(self, *args, **options):
        if options["keep"] < 1:
            raise CommandError("--keep precisa ser pelo menos 1.")
        source = Path(settings.DATABASES["default"]["NAME"])
        if not source.is_file():
            raise CommandError(f"Banco não encontrado: {source}")
        folder = Path(options["dir"]).expanduser().resolve()
        if folder.is_relative_to(Path(settings.STATIC_ROOT).resolve()):
            raise CommandError("A pasta das cópias não pode ficar dentro dos arquivos públicos.")
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)

        final = folder / timezone.localtime().strftime("db-%Y%m%d-%H%M%S-%f.sqlite3")
        partial = final.with_suffix(".parcial")
        try:
            # Criado já com permissão restrita: o banco tem senhas (hash) e e-mails.
            os.close(os.open(partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            with closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True, timeout=20)) as origin:
                with closing(sqlite3.connect(partial)) as copy:
                    origin.backup(copy)
                expected = triggers(origin)
            reason = problem(partial, expected)
            if reason:
                raise CommandError(f"Cópia recusada: {reason}. As cópias anteriores foram mantidas.")
            os.replace(partial, final)
        except (sqlite3.Error, OSError) as error:
            raise CommandError(f"Não foi possível copiar o banco: {error}") from error
        finally:
            partial.unlink(missing_ok=True)

        copies = sorted((p for p in folder.iterdir() if NAME.match(p.name)), reverse=True)
        for old in copies[options["keep"]:]:
            old.unlink()
        self.stdout.write(self.style.SUCCESS(
            f"Cópia conferida: {final} ({final.stat().st_size // 1024} KB). "
            f"Guardadas: {min(len(copies), options['keep'])}."
        ))
