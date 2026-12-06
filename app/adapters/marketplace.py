"""Adaptadores de marketplace: interface + adaptador de exemplo.

Uma integração real (Shopee, Mercado Livre, Amazon, etc.) é um novo
adaptador que implementa `AdaptadorMarketplace`. O adaptador de exemplo
lê os produtos fictícios de `produtos_exemplo.json` e não chama nenhuma
API externa — serve para testar o fluxo sem credenciais.
"""

import json
import os


class AdaptadorMarketplace:
    """Interface que todo adaptador de marketplace precisa implementar."""

    nome = "base"

    def listar_produtos(self) -> list[dict]:
        raise NotImplementedError

    def buscar_produto(self, termo: str) -> dict | None:
        raise NotImplementedError

    def verificar_estoque(self, produto_id: str) -> dict:
        raise NotImplementedError

    def criar_pedido(self, produto_id: str, quantidade: int) -> dict:
        raise NotImplementedError


class AdaptadorExemplo(AdaptadorMarketplace):
    """Adaptador de exemplo: dados locais fictícios, sem API externa."""

    nome = "exemplo"

    def __init__(self) -> None:
        caminho = os.path.join(os.path.dirname(__file__), "produtos_exemplo.json")
        with open(caminho, encoding="utf-8") as arquivo:
            self.produtos = json.load(arquivo)

    def listar_produtos(self) -> list[dict]:
        return [dict(p) for p in self.produtos]

    def buscar_produto(self, termo: str) -> dict | None:
        termo = termo.lower()
        for produto in self.produtos:
            if termo in produto["nome"].lower() or termo in produto["id"]:
                return dict(produto)
        return None

    def verificar_estoque(self, produto_id: str) -> dict:
        produto = self._por_id(produto_id)
        return {
            "produto_id": produto["id"],
            "nome": produto["nome"],
            "estoque": produto["estoque"],
            "disponivel": produto["estoque"] > 0,
        }

    def criar_pedido(self, produto_id: str, quantidade: int) -> dict:
        produto = self._por_id(produto_id)
        if quantidade <= 0:
            raise ValueError("Quantidade precisa ser maior que zero.")
        if quantidade > produto["estoque"]:
            raise ValueError(
                f"Estoque insuficiente: {produto['estoque']} unidade(s) de '{produto['nome']}'."
            )
        return {
            "produto_id": produto["id"],
            "nome": produto["nome"],
            "quantidade": quantidade,
            "preco_unitario": produto["preco"],
            "total": round(quantidade * produto["preco"], 2),
            "estado": "criado",
        }

    def _por_id(self, produto_id: str) -> dict:
        for produto in self.produtos:
            if produto["id"] == produto_id:
                return produto
        raise ValueError(f"Produto não encontrado: '{produto_id}'")


def obter_adaptador(nome: str = "exemplo") -> AdaptadorMarketplace:
    """Devolve o adaptador pedido. Hoje só existe o de exemplo."""
    if nome == "exemplo":
        return AdaptadorExemplo()
    raise ValueError(f"Adaptador desconhecido: '{nome}'")
