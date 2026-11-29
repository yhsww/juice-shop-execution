"""Servidor local com HTTPS (somente desenvolvimento).

Uso: python manage.py runhttps [endereço:porta]     (padrão 127.0.0.1:8443)

Na primeira execução, gera em review-app/.certs/ (fora do Git):
- uma autoridade certificadora local (ca.crt) que, por restrição de nomes,
  só pode emitir certificados para localhost, 127.0.0.1 e ::1 — mesmo que a
  chave vaze, não serve para se passar por nenhum outro site;
- o certificado do servidor (localhost.crt), assinado por ela.

Para o navegador não exibir aviso, confie apenas no ca.crt (ver README).
Em produção o HTTPS fica com o proxy do PythonAnywhere; este comando se recusa
a rodar com REVIEW_DEBUG=false.
"""
from __future__ import annotations

import datetime
import ipaddress
import socketserver
import ssl
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from django.conf import settings
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.management.base import BaseCommand, CommandError
from django.core.wsgi import get_wsgi_application

CERT_DIR = Path(settings.BASE_DIR) / ".certs"
LOCAL_NAMES = [x509.DNSName("localhost")]
LOCAL_IPS = [ipaddress.ip_address("127.0.0.1"), ipaddress.ip_address("::1")]


def _write_key(path: Path, key) -> None:
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _ca(now):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Revisão de Cenários — CA local (somente localhost)")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=825))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False,
                                     data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                     crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
        # Só pode emitir para nomes locais: protege o computador se a chave vazar.
        .add_extension(x509.NameConstraints(
            permitted_subtrees=LOCAL_NAMES + [x509.IPAddress(ipaddress.ip_network("127.0.0.1/32")),
                                              x509.IPAddress(ipaddress.ip_network("::1/128"))],
            excluded_subtrees=None), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    return key, cert


def _server_cert(ca_key, ca_cert, now):
    key = ec.generate_private_key(ec.SECP256R1())
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=397))  # limite aceito pelos navegadores
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                     data_encipherment=False, key_agreement=False, key_cert_sign=False,
                                     crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.SubjectAlternativeName(LOCAL_NAMES + [x509.IPAddress(ip) for ip in LOCAL_IPS]),
                       critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    return key, cert


def ensure_certificates(out=print) -> tuple[Path, Path]:
    """Gera a CA local e o certificado do servidor, se ainda não existirem ou se vencerem em menos de 30 dias."""
    CERT_DIR.mkdir(exist_ok=True)
    ca_crt, ca_key = CERT_DIR / "ca.crt", CERT_DIR / "ca.key"
    srv_crt, srv_key = CERT_DIR / "localhost.crt", CERT_DIR / "localhost.key"
    now = datetime.datetime.now(datetime.timezone.utc)

    if ca_crt.exists() and ca_key.exists():
        ca_cert = x509.load_pem_x509_certificate(ca_crt.read_bytes())
        ca_private = serialization.load_pem_private_key(ca_key.read_bytes(), password=None)
    else:
        ca_private, ca_cert = _ca(now)
        _write_key(ca_key, ca_private)
        ca_crt.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
        out(f"CA local criada: {ca_crt}")

    renew = True
    if srv_crt.exists() and srv_key.exists():
        current = x509.load_pem_x509_certificate(srv_crt.read_bytes())
        renew = current.not_valid_after_utc - now < datetime.timedelta(days=30)
    if renew:
        key, cert = _server_cert(ca_private, ca_cert, now)
        _write_key(srv_key, key)
        srv_crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        out(f"Certificado do servidor criado: {srv_crt}")
    return srv_crt, srv_key


class _ThreadingServer(socketserver.ThreadingMixIn, WSGIServer):
    daemon_threads = True


class _HttpsHandler(WSGIRequestHandler):
    def get_environ(self):
        environ = super().get_environ()
        environ["HTTPS"] = "on"  # request.is_secure() verdadeiro, como atrás do proxy em produção
        return environ

    def log_message(self, format, *args):  # noqa: A002 — assinatura do wsgiref
        self.server.out(f"{self.address_string()} {format % args}")


class Command(BaseCommand):
    help = "Servidor de desenvolvimento com HTTPS e certificado local (padrão https://localhost:8443)."

    def add_arguments(self, parser):
        parser.add_argument("addrport", nargs="?", default="127.0.0.1:8443")

    def handle(self, *args, addrport: str, **options):
        if not settings.DEBUG:
            raise CommandError("runhttps é só para desenvolvimento; em produção o HTTPS fica com o proxy.")
        host, _, port = addrport.rpartition(":")
        host = host or "127.0.0.1"
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise CommandError("Por segurança, runhttps só escuta em 127.0.0.1, localhost ou ::1.")
        crt, key = ensure_certificates(self.stdout.write)

        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(crt, key)

        app = StaticFilesHandler(get_wsgi_application())
        httpd = make_server(host, int(port), app, server_class=_ThreadingServer, handler_class=_HttpsHandler)
        httpd.out = self.stdout.write
        httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
        self.stdout.write(self.style.SUCCESS(f"HTTPS em https://localhost:{port}/  (Ctrl+C para parar)"))
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            self.stdout.write("Servidor encerrado.")
        finally:
            httpd.server_close()
