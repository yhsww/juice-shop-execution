"""Modelos do review-app.

Regras que o banco precisa garantir, não só a tela:
- cada avaliador tem no máximo uma avaliação por cenário;
- todo salvamento de avaliação gera uma revisão (histórico imutável);
- o registro de auditoria só aceita inclusão.
"""
import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import PermissionDenied
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class Role(models.TextChoices):
        EVALUATOR_A = "evaluator_a", "Avaliador A"
        EVALUATOR_B = "evaluator_b", "Avaliador B"
        MODERATOR = "moderator", "Moderador"

    role = models.CharField("papel", max_length=20, choices=Role.choices)

    @property
    def is_evaluator(self) -> bool:
        return self.role in {self.Role.EVALUATOR_A, self.Role.EVALUATOR_B}

    @property
    def is_moderator(self) -> bool:
        return self.role == self.Role.MODERATOR


class Evaluation(models.Model):
    class Verdict(models.TextChoices):
        CONFORME = "conforme", "Conforme"
        RESSALVAS = "ressalvas", "Conforme com ressalvas"
        NAO_CONFORME = "nao_conforme", "Não conforme"

    scenario_id = models.CharField("cenário", max_length=20, db_index=True)
    evaluator = models.ForeignKey(User, on_delete=models.PROTECT, related_name="evaluations")
    verdict = models.CharField("veredito", max_length=20, choices=Verdict.choices)
    comment = models.TextField("comentário geral", blank=True)
    step_comments = models.JSONField("comentários por passo", default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["scenario_id", "evaluator"], name="one_evaluation_per_evaluator"),
        ]
        ordering = ["scenario_id"]

    def __str__(self) -> str:
        return f"{self.scenario_id} · {self.evaluator}"


class EvaluationRevision(models.Model):
    """Fotografia de cada salvamento: permite ver a evolução de uma avaliação."""

    evaluation = models.ForeignKey(Evaluation, on_delete=models.PROTECT, related_name="revisions")
    number = models.PositiveIntegerField()
    verdict = models.CharField(max_length=20, choices=Evaluation.Verdict.choices)
    comment = models.TextField(blank=True)
    step_comments = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["evaluation", "number"], name="unique_revision_number"),
        ]
        ordering = ["evaluation", "number"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionDenied("Revisões não podem ser alteradas.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Revisões não podem ser apagadas.")


class AuditEvent(models.Model):
    """Quem fez o quê e quando. Só inclusão: alterar ou apagar é recusado."""

    class Action(models.TextChoices):
        LOGIN = "login", "Entrou"
        LOGOUT = "logout", "Saiu"
        VIEW_SCENARIO = "view_scenario", "Abriu cenário"
        SAVE_EVALUATION = "save_evaluation", "Salvou avaliação"
        DENIED = "denied", "Acesso negado"
        INVITE_CREATED = "invite_created", "Gerou convite"
        INVITE_ACCEPTED = "invite_accepted", "Criou a conta pelo convite"
        LOGIN_FAILED = "login_failed", "Senha incorreta"
        LOGIN_LOCKED = "login_locked", "Login bloqueado por excesso de tentativas"
        MESSAGE_SENT = "message_sent", "Enviou mensagem"
        NOTE_ADDED = "note_added", "Registrou nota da moderação"
        REVISION_REQUESTED = "revision_requested", "Solicitou revisão"
        REVISION_CANCELLED = "revision_cancelled", "Cancelou solicitação de revisão"
        REVISION_RESOLVED = "revision_resolved", "Atendeu solicitação de revisão"
        PASSWORD_SET = "password_set", "Definiu a senha pelo convite"
        PASSWORD_CHANGED = "password_changed", "Trocou a senha"
        INVITE_CANCELLED = "invite_cancelled", "Cancelou convite"
        ACCESS_CHANGED = "access_changed", "Alterou o acesso de um avaliador"
        DECISION_MADE = "decision_made", "Registrou o veredito final"

    actor = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="audit_events")
    action = models.CharField(max_length=30, choices=Action.choices)
    scenario_id = models.CharField(max_length=20, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionDenied("O registro de auditoria não pode ser alterado.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("O registro de auditoria não pode ser apagado.")


class Invite(models.Model):
    """Convite de uso único para um papel. Quem recebe escolhe usuário e senha.

    Só o hash do código fica no banco: o link completo aparece uma única vez,
    para quem gerou o convite.
    """

    VALID_FOR = timedelta(days=7)

    role = models.CharField("papel", max_length=20, choices=User.Role.choices)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="invites_created", editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(editable=False)
    used_at = models.DateTimeField(null=True, blank=True, editable=False)
    used_by = models.OneToOneField(User, on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="invite", editable=False)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "convite"

    def __str__(self) -> str:
        return f"Convite {self.get_role_display()} ({self.status})"

    @staticmethod
    def hash_token(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    @classmethod
    def issue(cls, role: str, created_by: User) -> tuple["Invite", str]:
        token = secrets.token_urlsafe(32)
        invite = cls.objects.create(
            role=role,
            token_hash=cls.hash_token(token),
            created_by=created_by,
            expires_at=timezone.now() + cls.VALID_FOR,
        )
        return invite, token

    @classmethod
    def find(cls, token: str) -> "Invite | None":
        return cls.objects.filter(token_hash=cls.hash_token(token)).first()

    @property
    def status(self) -> str:
        if self.used_at:
            return "usado"
        if timezone.now() >= self.expires_at:
            return "expirado"
        return "pendente"

    @property
    def is_usable(self) -> bool:
        return self.status == "pendente"


class FailedLogin(models.Model):
    """Tentativas de login com senha errada, para o bloqueio temporário.

    Tabela operacional (pode ser limpa); o registro permanente fica na auditoria.
    Contada por nome de usuário, não por IP: atrás de um proxy todos os
    acessos podem chegar com o mesmo IP.
    """

    username = models.CharField(max_length=150, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class AppendOnlyModel(models.Model):
    """Registros que só aceitam inclusão (alterar ou apagar é recusado)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionDenied("Este registro não pode ser alterado.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Este registro não pode ser apagado.")


class FinalDecision(AppendOnlyModel):
    """Veredito final da moderação sobre um cenário, depois de comparar A e B.

    Cada mudança é um registro novo; vale o mais recente. Assim o relatório
    mostra a decisão atual e o histórico continua íntegro.
    """

    scenario_id = models.CharField(max_length=20, db_index=True)
    verdict = models.CharField(max_length=20, choices=Evaluation.Verdict.choices)
    reason = models.TextField(max_length=2000, blank=True, default="")
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name="final_decisions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    @classmethod
    def current(cls) -> dict[str, "FinalDecision"]:
        """A decisão vigente de cada cenário (a mais recente)."""
        latest: dict[str, FinalDecision] = {}
        for decision in cls.objects.select_related("author").order_by("created_at", "pk"):
            latest[decision.scenario_id] = decision
        return latest


class Conversation(models.Model):
    """Conversa entre o moderador e UM avaliador sobre UM cenário.

    Não existe conversa entre avaliadores: cada conversa pertence a um único
    avaliador, e só ele e o moderador a veem.
    """

    scenario_id = models.CharField(max_length=20, db_index=True)
    evaluator = models.ForeignKey(User, on_delete=models.PROTECT, related_name="conversations")
    created_at = models.DateTimeField(auto_now_add=True)
    # Leitura: mensagens da outra parte depois destes instantes contam como não lidas.
    evaluator_read_at = models.DateTimeField(null=True, blank=True)
    moderator_read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["scenario_id", "evaluator"], name="one_conversation_per_evaluator_scenario"),
        ]
        ordering = ["scenario_id"]

    def unread_for(self, user) -> int:
        if user.is_moderator:
            since, from_moderator = self.moderator_read_at, False
        else:
            since, from_moderator = self.evaluator_read_at, True
        messages = self.messages.filter(from_moderator=from_moderator)
        if since:
            messages = messages.filter(created_at__gt=since)
        return messages.count()


class Message(AppendOnlyModel):
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name="messages")
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name="messages")
    from_moderator = models.BooleanField()
    body = models.TextField(max_length=4000)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at", "pk"]


class ModeratorNote(AppendOnlyModel):
    """Comentário do moderador sobre um cenário. Visível só para a moderação."""

    scenario_id = models.CharField(max_length=20, db_index=True)
    step = models.CharField(max_length=10, blank=True, default="")  # vazio = cenário como um todo
    # Evidência comentada dentro do passo: "" = o passo, "captura" = a captura de tela,
    # "api:N" = a N-ésima chamada de API do passo (a partir de 0).
    target = models.CharField(max_length=20, blank=True, default="")
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name="moderator_notes")
    body = models.TextField(max_length=4000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class RevisionRequest(models.Model):
    """Pedido do moderador para que um avaliador revise um cenário.

    Fica aberto até o avaliador salvar a avaliação de novo (atendido) ou o
    moderador cancelar. Um pedido aberto por avaliador e cenário.
    """

    class Status(models.TextChoices):
        OPEN = "open", "Aberta"
        RESOLVED = "resolved", "Atendida"
        CANCELLED = "cancelled", "Cancelada"

    scenario_id = models.CharField(max_length=20, db_index=True)
    evaluator = models.ForeignKey(User, on_delete=models.PROTECT, related_name="revision_requests")
    requested_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="revision_requests_made")
    reason = models.TextField(max_length=2000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    resolved_by_revision = models.ForeignKey("EvaluationRevision", on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["scenario_id", "evaluator"], condition=models.Q(status="open"),
                                    name="one_open_request_per_evaluator_scenario"),
        ]
