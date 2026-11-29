#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys


def main():
    """Run administrative tasks."""
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    # Uso local: liga o modo de desenvolvimento se nada foi definido. Onde existe
    # REVIEW_SECRET_KEY (o servidor de produção), os comandos rodam em modo produção:
    # assim seed_demo e runhttps se recusam a rodar lá (auditoria F-12).
    if 'REVIEW_SECRET_KEY' not in os.environ:
        os.environ.setdefault('REVIEW_DEBUG', 'true')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
