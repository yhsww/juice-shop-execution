"""Dados de identidade disponíveis em todos os templates."""
from django.conf import settings


def site(request):
    return {"app_name": settings.REVIEW_SITE_NAME, "study_name": settings.REVIEW_STUDY_NAME}
