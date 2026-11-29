"""Cria contas fictícias para testar localmente (nunca use em produção).

Uso: python manage.py seed_demo
Contas: avaliador_a, avaliador_b, moderador — senha de demonstração impressa no fim.
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from review.models import User

DEMO_PASSWORD = "demo-juice-2026"
ACCOUNTS = (
    ("avaliador_a", "Avaliador A (demo)", User.Role.EVALUATOR_A),
    ("avaliador_b", "Avaliador B (demo)", User.Role.EVALUATOR_B),
    ("moderador", "Moderador (demo)", User.Role.MODERATOR),
)


class Command(BaseCommand):
    help = "Cria contas de demonstração (apenas com REVIEW_DEBUG=true)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo só roda em modo de desenvolvimento.")
        demo = {username for username, _, _ in ACCOUNTS}
        if User.objects.exclude(username__in=demo).exists():
            raise CommandError("O banco já tem contas reais; seed_demo só roda num banco vazio ou só de demonstração.")
        for username, name, role in ACCOUNTS:
            user, created = User.objects.get_or_create(username=username, defaults={"first_name": name, "role": role})
            user.set_password(DEMO_PASSWORD)
            user.save()
            self.stdout.write(f"{'criado' if created else 'atualizado'}: {username} ({user.get_role_display()})")
        self.stdout.write(self.style.WARNING(f"Senha de demonstração: {DEMO_PASSWORD}"))
