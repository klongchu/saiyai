from __future__ import annotations

import ipaddress
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def _detect_local_ipv4s() -> list[ipaddress.IPv4Address]:
    found: set[ipaddress.IPv4Address] = {ipaddress.IPv4Address("127.0.0.1")}
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        found.add(ipaddress.IPv4Address(sock.getsockname()[0]))
        sock.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, family=socket.AF_INET):
            ip_str = info[4][0]
            if not ip_str.startswith("169.254."):
                found.add(ipaddress.IPv4Address(ip_str))
    except Exception:
        pass
    return sorted(found, key=lambda ip: str(ip))


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    tls_dir = root / "data" / "tls"
    tls_dir.mkdir(parents=True, exist_ok=True)
    cert_path = tls_dir / "lan.crt"
    key_path = tls_dir / "lan.key"

    local_ips = _detect_local_ipv4s()

    if cert_path.is_file() and key_path.is_file():
        try:
            existing = x509.load_pem_x509_certificate(cert_path.read_bytes())
            san_ext = existing.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            existing_ips = {
                str(ip) for ip in san_ext.get_values_for_type(x509.IPAddress)
            }
            if all(str(ip) in existing_ips for ip in local_ips) and existing.not_valid_after_utc > datetime.now(UTC) + timedelta(days=30):
                print(f"LAN TLS certificate already valid for: {', '.join(str(ip) for ip in local_ips)}")
                return
        except Exception:
            pass

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "SaiYai LAN Gateway"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Klongchu SaiYai"),
        ]
    )

    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.IPv6Address("::1")),
    ] + [x509.IPAddress(ip) for ip in local_ips]

    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .sign(key, hashes.SHA256())
    )

    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print(f"Generated LAN TLS cert ({cert_path}) for: {', '.join(str(ip) for ip in local_ips)}")


if __name__ == "__main__":
    main()
