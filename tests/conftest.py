"""Configuração dos testes: banco SQLite temporário, recriado a cada teste.

O caminho do banco é definido por variável de ambiente ANTES de qualquer
módulo da app ser importado, porque store.py lê a variável a cada chamada.
"""

import os
import tempfile

os.environ["BOT_AGENCY_DB"] = os.path.join(tempfile.mkdtemp(prefix="bot-agency-teste-"), "teste.db")

import pytest  # noqa: E402

from app import store  # noqa: E402
from app.registry import sincronizar_bots  # noqa: E402


@pytest.fixture(autouse=True)
def _banco_limpo():
    caminho = os.environ["BOT_AGENCY_DB"]
    if os.path.exists(caminho):
        os.remove(caminho)
    store.init_db()
    sincronizar_bots()
    yield
