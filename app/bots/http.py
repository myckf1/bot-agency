"""Cliente HTTP dos bots.

Por que este módulo existe: o `httpx` lê o proxy das variáveis de
ambiente, mas quebra ao interpretar entradas IPv6 com colchetes no
`NO_PROXY` (ex.: `[::1]` -> erro "Invalid port"). Sem proxy, a saída
direta é bloqueada neste ambiente.

Solução: ler o proxy do ambiente (`HTTPS_PROXY`/`HTTP_PROXY`) e passá-lo
explicitamente ao cliente, com `trust_env=False` (ignora o `NO_PROXY`
problemático). A credencial do proxy nunca é escrita em log ou arquivo:
ela só é lida da variável de ambiente em tempo de execução.
"""

import os
import ssl

import httpx

USER_AGENT = "Mozilla/5.0 (Bot Agency; acesso publico)"


def _proxy_da_env() -> str | None:
    for variavel in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        valor = os.environ.get(variavel)
        if valor:
            return valor
    return None


def _contexto_ssl() -> ssl.SSLContext:
    """Contexto TLS usando o bundle de CAs do ambiente (SSL_CERT_FILE).

    O httpx usa o bundle do certifi por padrão e ignora o SSL_CERT_FILE,
    mas o proxy de saída deste ambiente tem CA própria — sem esse bundle
    a verificação falha com "self-signed certificate in chain".
    """
    cafile = os.environ.get("SSL_CERT_FILE")
    if cafile and os.path.exists(cafile):
        return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


def cliente_http(timeout: int = 15) -> httpx.Client:
    """Cliente HTTP pronto para páginas públicas (com proxy do ambiente)."""
    return httpx.Client(
        proxy=_proxy_da_env(),
        trust_env=False,
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
        verify=_contexto_ssl(),
    )


def baixar(url: str, params: dict | None = None, timeout: int = 15) -> httpx.Response:
    """GET simples numa URL pública; levanta exceção se falhar."""
    with cliente_http(timeout=timeout) as cliente:
        resposta = cliente.get(url, params=params)
        resposta.raise_for_status()
        return resposta
