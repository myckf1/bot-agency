"""Bot de marketplace: produtos, preços, estoque e pedidos.

Usa o adaptador de exemplo (`app/adapters/marketplace.py`) com dados
locais fictícios — sem integração real e sem nenhuma credencial. Uma
integração de verdade é um novo adaptador que implementa a mesma
interface. Pedidos criados ficam registrados no SQLite (tabela pedidos).

Ações (campo `acao` na entrada):
- listar_produtos: catálogo de exemplo
- consultar_produto: busca por nome ou id (campo `termo`)
- verificar_estoque: estoque de um produto (campo `produto_id`)
- criar_pedido: registra o pedido (campos `produto_id`, `quantidade`)
- cacar_ofertas: ofertas do catálogo de exemplo ordenadas por desconto
  (só produtos com preço antigo e estoque; campo `limite`)
"""

import itertools

from app import store
from app.adapters.marketplace import obter_adaptador
from app.bots.base import BotBase, campo_obrigatorio


class MarketplaceBot(BotBase):
    nome = "marketplace"
    descricao = "Consulta produtos, preços, estoque e registra pedidos (dados de exemplo locais)."
    capacidades = ["marketplace", "produtos", "precos", "estoque", "pedidos", "fotos"]
    palavras_chave = ["produto", "produtos", "preco", "preço", "estoque", "pedido", "pedidos", "catalogo", "catálogo", "comprar", "foto", "fotos"]
    papel = "Catálogo e pedidos"
    prioridade = 7
    skills = ["caca-ofertas-geral", "smb_product_shots", "remember_products"]

    def __init__(self) -> None:
        self.adaptador = obter_adaptador("exemplo")

    def executar(self, entrada: dict) -> dict:
        acao = str(entrada.get("acao", "listar_produtos")).lower()
        if acao == "listar_produtos":
            produtos = self.adaptador.listar_produtos()
            return self._resultado(
                f"Catálogo de exemplo: {len(produtos)} produto(s).",
                {"acao": acao, "produtos": produtos, "fonte": "dados de exemplo locais"},
            )
        if acao == "consultar_produto":
            termo = campo_obrigatorio(entrada, "termo")
            produto = self.adaptador.buscar_produto(termo)
            if produto is None:
                return self._erro(f"Produto não encontrado no catálogo de exemplo: '{termo}'.", {"acao": acao, "termo": termo})
            return self._resultado(f"Produto encontrado: {produto['nome']}.", {"acao": acao, "produto": produto})
        if acao == "verificar_estoque":
            produto_id = campo_obrigatorio(entrada, "produto_id")
            try:
                info = self.adaptador.verificar_estoque(produto_id)
            except ValueError as erro:
                return self._erro(str(erro), {"acao": acao, "produto_id": produto_id})
            return self._resultado(
                f"Estoque de {info['nome']}: {info['estoque']} unidade(s).",
                {"acao": acao, **info},
            )
        if acao == "cacar_ofertas":
            limite = int(entrada.get("limite", 5))
            ofertas = []
            for produto in self.adaptador.listar_produtos():
                antigo = produto.get("preco_antigo")
                preco = produto.get("preco")
                if not antigo or not preco or antigo <= preco:
                    continue
                if produto.get("estoque", 0) <= 0:
                    continue
                desconto = round((antigo - preco) / antigo * 100, 1)
                ofertas.append({**produto, "desconto_pct": desconto})
            ofertas.sort(key=lambda p: p["desconto_pct"], reverse=True)
            ofertas = ofertas[:max(1, limite)]
            return self._resultado(
                f"{len(ofertas)} oferta(s) encontrada(s) no catálogo de exemplo.",
                {"acao": acao, "ofertas": ofertas, "fonte": "dados de exemplo locais"},
            )
        if acao == "criar_pedido":
            produto_id = campo_obrigatorio(entrada, "produto_id")
            quantidade = int(campo_obrigatorio(entrada, "quantidade"))
            try:
                pedido = self.adaptador.criar_pedido(produto_id, quantidade)
            except ValueError as erro:
                return self._erro(str(erro), {"acao": acao, "produto_id": produto_id})
            numero = f"PED-{store.listar_pedidos().__len__() + 1:04d}"
            registrado = store.criar_pedido(numero, pedido["nome"], quantidade, pedido["preco_unitario"])
            return self._resultado(
                f"Pedido {numero} criado: {quantidade}x {pedido['nome']} (R$ {pedido['total']:.2f}).",
                {"acao": acao, "pedido": registrado, "fonte": "dados de exemplo locais"},
            )
        return self._erro(
            f"Ação desconhecida: '{acao}'. Use listar_produtos, consultar_produto, verificar_estoque, criar_pedido ou cacar_ofertas.",
            {"acao": acao},
        )
