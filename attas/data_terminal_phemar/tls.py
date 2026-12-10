"""Certificate trust and link level for the Terminal's own HTTPS clients.

They ignore the environment's proxy settings (trust_env=False), which also drops SSL_CERT_FILE. This keeps
the public certificate authorities and adds the ones SSL_CERT_FILE and SSL_CERT_DIR name, so a computer can trust a
site whose certificate a local authority signed (the local dev site behind Caddy). Unset, nothing changes.

The context comes from `prompits.core.tls`, at the level of the work that asks (the window's account's).
"""
from prompits.core import tls


def verify(level=None):
    return tls.client_context(level)
