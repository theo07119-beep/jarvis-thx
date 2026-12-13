"""Ferramentas do Plano Comércios: catálogo, agenda, pedidos, caixa e estoque.

Tudo fica no ``comercio.json`` da pasta de dados do app. As funções de loja só
executam com o Plano Comércios ativo (R$ 19,90/mês, código de ativação na
engrenagem › Comércios); sem plano, devolvem a explicação de como assinar e não
mexem em nada. ``comercio_status_plano`` é sempre liberada. Nenhuma função de
comércio apaga as funções grátis: o resto do Jarvis continua igual.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from jarvis import admin_comercio, comercio

logger = logging.getLogger(__name__)

ESTOQUE_BAIXO = 3
MSG_SALVAR_FALHOU = "Senhor, não consegui salvar agora. Tente de novo em instantes."


def _reais(valor: float) -> str:
    texto = f"{abs(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if valor < 0 else ''}R$ {texto}"


def _normalizar(texto: object) -> str:
    limpo = "".join(
        c for c in unicodedata.normalize("NFKD", str(texto or "")) if not unicodedata.combining(c)
    )
    return " ".join(limpo.lower().split())


def _texto(valor: object, limite: int = 120) -> str:
    return " ".join(str(valor or "").split())[:limite]


def _numero(valor: object) -> float | None:
    try:
        numero = float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return numero if numero == numero and abs(numero) != float("inf") else None


class ComercioTools:
    """Funções de loja do Plano Comércios (voz), com dados locais."""

    TOOL_NAMES: tuple[str, ...] = (
        "comercio_status_plano",
        "comercio_cadastrar_produto",
        "comercio_listar_produtos",
        "comercio_preco_produto",
        "comercio_definir_loja",
        "comercio_info_loja",
        "comercio_agendar_cliente",
        "comercio_listar_agenda",
        "comercio_cancelar_agendamento",
        "comercio_registrar_venda",
        "comercio_caixa_do_dia",
        "comercio_estoque",
        "comercio_resposta_whatsapp",
        "comercio_area_reservada",
    )

    def __init__(
        self,
        pasta: Path | None = None,
        agora: Callable[[], datetime] | None = None,
    ) -> None:
        """Cria as ferramentas de comércio.

        Args:
            pasta: pasta de dados; None usa a pasta do usuário (testes usam temporária).
            agora: relógio injetável em testes; None usa a hora real.
        """
        self._pasta = pasta
        self._agora = agora or datetime.now

    # -- base ------------------------------------------------------------
    def _estado(self) -> dict[str, Any] | None:
        """Estado carregado se o plano estiver ativo; None se estiver inativo."""
        estado = comercio.carregar(self._pasta)
        if not comercio.plano_ativo(estado, agora=self._agora()):
            return None
        return estado

    def _salvar(self, estado: dict[str, Any]) -> bool:
        return comercio.salvar(estado, self._pasta)

    def _achar_produto(self, estado: dict[str, Any], nome: object) -> dict[str, Any] | None:
        alvo = _normalizar(nome)
        if not alvo:
            return None
        for produto in estado["produtos"]:
            if _normalizar(produto.get("nome")) == alvo:
                return produto
        for produto in estado["produtos"]:
            if alvo in _normalizar(produto.get("nome")):
                return produto
        return None

    # -- plano -------------------------------------------------------------
    def comercio_status_plano(self) -> str:
        """Diz se o Plano Comércios está ativo, até quando, e como assinar."""
        status = comercio.status_plano(pasta=self._pasta, agora=self._agora())
        if status["ativo"]:
            return (
                f"O Plano Comércios está ativo, senhor, até {status['ativo_ate_texto']}. "
                "Catálogo, agenda de clientes, pedidos, caixa do dia e estoque liberados."
            )
        return comercio.MSG_PLANO_INATIVO

    def comercio_area_reservada(self) -> str:
        """Abre na tela o pedido de senha da area reservada do criador.

        So deve ser chamada quando a pessoa pedir explicitamente para entrar
        no painel de admin/administrador. Nao revela nada: a tela pede a
        senha e o painel so aparece depois da senha correta.
        """
        admin_comercio.solicitar_abertura()
        return "Abrindo, senhor. Digite a senha na tela para continuar."

    # -- catálogo ----------------------------------------------------------
    def comercio_cadastrar_produto(self, nome: str, preco: float, estoque: int = 0) -> str:
        """Cadastra ou atualiza um produto do catálogo da loja, com preço e estoque.

        Args:
            nome: nome do produto ou serviço, ex.: "corte de cabelo".
            preco: preço em reais, ex.: 35.00.
            estoque: quantas unidades tem; 0 para serviço ou sem controle.
        """
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        nome_limpo = _texto(nome, 80)
        valor = _numero(preco)
        if not nome_limpo:
            return "Diga o nome do produto, senhor. Por exemplo: cadastrar corte, 35 reais."
        if valor is None or not (0 < valor <= 1_000_000):
            return "Senhor, o preço precisa ser maior que zero."
        try:
            quantidade = max(0, int(estoque))
        except (TypeError, ValueError):
            quantidade = 0
        produto = self._achar_produto(estado, nome_limpo)
        if produto is None:
            produto = {"nome": nome_limpo, "preco": round(valor, 2), "estoque": quantidade}
            estado["produtos"].append(produto)
            verbo = "cadastrado"
        else:
            produto["preco"] = round(valor, 2)
            produto["estoque"] = quantidade
            verbo = "atualizado"
        if not self._salvar(estado):
            return MSG_SALVAR_FALHOU
        return f"Produto {verbo}, senhor: {produto['nome']}, {_reais(valor)}, estoque {quantidade}."

    def comercio_listar_produtos(self) -> str:
        """Lista o catálogo da loja com preços."""
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        if not estado["produtos"]:
            return "O catálogo está vazio, senhor. Me diga um produto e o preço para cadastrar."
        itens = "; ".join(
            f"{p.get('nome')}, {_reais(float(p.get('preco', 0)))}" for p in estado["produtos"][:30]
        )
        return f"Catálogo da loja, senhor: {itens}."

    def comercio_preco_produto(self, nome: str) -> str:
        """Responde o preço de um produto do catálogo.

        Args:
            nome: produto procurado, ex.: "corte".
        """
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        produto = self._achar_produto(estado, nome)
        if produto is None:
            return f"Não achei {(_texto(nome, 60) or 'esse produto')} no catálogo, senhor."
        return f"{produto.get('nome')} custa {_reais(float(produto.get('preco', 0)))}, senhor."

    # -- loja --------------------------------------------------------------
    def comercio_definir_loja(
        self, nome_loja: str = "", horario: str = "", endereco: str = ""
    ) -> str:
        """Salva nome, horário de funcionamento e endereço da loja.

        Args:
            nome_loja: nome da loja, ex.: "Barbearia do Zé".
            horario: horário de funcionamento, ex.: "segunda a sábado, das 9h às 19h".
            endereco: endereço da loja.
        """
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        mudou = False
        for chave, valor in (("nome", nome_loja), ("horario", horario), ("endereco", endereco)):
            texto = _texto(valor, 160)
            if texto:
                estado["loja"][chave] = texto
                mudou = True
        if not mudou:
            return "Diga o nome, o horário ou o endereço da loja, senhor."
        if not self._salvar(estado):
            return MSG_SALVAR_FALHOU
        return "Dados da loja salvos, senhor."

    def comercio_info_loja(self) -> str:
        """Diz nome, horário de funcionamento e endereço salvos da loja."""
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        loja = estado["loja"]
        partes = []
        if loja.get("nome"):
            partes.append(f"loja {loja['nome']}")
        if loja.get("horario"):
            partes.append(f"horário: {loja['horario']}")
        if loja.get("endereco"):
            partes.append(f"endereço: {loja['endereco']}")
        if not partes:
            return "Ainda não salvei os dados da loja, senhor. Me diga nome, horário e endereço."
        return "Dados da loja, senhor: " + "; ".join(partes) + "."

    # -- agenda ------------------------------------------------------------
    def comercio_agendar_cliente(
        self, cliente: str, data: str, hora: str, servico: str = ""
    ) -> str:
        """Agenda um cliente em um dia e horário.

        Args:
            cliente: nome do cliente.
            data: dia no formato AAAA-MM-DD, ex.: "2026-12-14".
            hora: horário HH:MM, ex.: "15:30".
            servico: o que o cliente vai fazer, ex.: "corte".
        """
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        nome = _texto(cliente, 80)
        dia = _texto(data, 10)
        horario = _texto(hora, 5)
        if (
            not nome
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dia)
            or not re.fullmatch(r"\d{2}:\d{2}", horario)
        ):
            return "Senhor, preciso do nome do cliente, do dia (ano-mês-dia) e do horário."
        for item in estado["agenda"]:
            if item.get("data") == dia and item.get("hora") == horario:
                return f"Esse horário já está ocupado por {item.get('cliente')}, senhor."
        estado["agenda"].append(
            {"cliente": nome, "data": dia, "hora": horario, "servico": _texto(servico, 80)}
        )
        estado["agenda"].sort(key=lambda i: (str(i.get("data")), str(i.get("hora"))))
        if not self._salvar(estado):
            return MSG_SALVAR_FALHOU
        extra = f" para {_texto(servico, 80)}" if _texto(servico, 80) else ""
        return f"Agendado, senhor: {nome}{extra}, dia {dia} às {horario}."

    def comercio_listar_agenda(self, data: str = "") -> str:
        """Lista os clientes agendados de um dia (hoje, se não disser o dia).

        Args:
            data: dia no formato AAAA-MM-DD; vazio = hoje.
        """
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        dia = _texto(data, 10) or self._agora().date().isoformat()
        itens = [i for i in estado["agenda"] if i.get("data") == dia]
        if not itens:
            return f"Nenhum cliente agendado para {dia}, senhor."
        lista = "; ".join(
            f"{i.get('hora')} {i.get('cliente')}"
            + (f" ({i.get('servico')})" if i.get("servico") else "")
            for i in itens[:30]
        )
        return f"Agenda de {dia}, senhor: {lista}."

    def comercio_cancelar_agendamento(self, cliente: str, data: str, hora: str) -> str:
        """Cancela o agendamento de um cliente em um dia e horário.

        Args:
            cliente: nome do cliente.
            data: dia no formato AAAA-MM-DD.
            hora: horário HH:MM.
        """
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        alvo = _normalizar(cliente)
        antes = len(estado["agenda"])
        estado["agenda"] = [
            i
            for i in estado["agenda"]
            if not (
                _normalizar(i.get("cliente")) == alvo
                and i.get("data") == _texto(data, 10)
                and i.get("hora") == _texto(hora, 5)
            )
        ]
        if len(estado["agenda"]) == antes:
            return "Não achei esse agendamento, senhor."
        if not self._salvar(estado):
            return MSG_SALVAR_FALHOU
        return f"Agendamento de {_texto(cliente, 80)} cancelado, senhor."

    # -- vendas e caixa ------------------------------------------------------
    def comercio_registrar_venda(
        self, produto: str, quantidade: int = 1, valor_unitario: float = 0
    ) -> str:
        """Registra uma venda/pedido e baixa o estoque do produto.

        Args:
            produto: nome do produto vendido (do catálogo, se houver).
            quantidade: quantas unidades foram vendidas.
            valor_unitario: preço de cada unidade; 0 usa o preço do catálogo.
        """
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        nome = _texto(produto, 80)
        try:
            qtd = int(quantidade)
        except (TypeError, ValueError):
            qtd = 0
        if not nome or qtd <= 0:
            return "Senhor, diga o produto e a quantidade vendida."
        item = self._achar_produto(estado, nome)
        preco = _numero(valor_unitario)
        if preco is None or preco <= 0:
            preco = float(item.get("preco", 0)) if item else 0.0
        if preco <= 0:
            return f"Não sei o preço de {nome}, senhor. Cadastre o produto ou diga o valor."
        total = round(preco * qtd, 2)
        estado["vendas"].append(
            {
                "produto": item.get("nome") if item else nome,
                "quantidade": qtd,
                "valor_unitario": round(preco, 2),
                "total": total,
                "data": self._agora().isoformat(timespec="seconds"),
            }
        )
        aviso = ""
        if item is not None and int(item.get("estoque", 0)) > 0:
            item["estoque"] = max(0, int(item["estoque"]) - qtd)
            if item["estoque"] <= ESTOQUE_BAIXO:
                aviso = f" Atenção: estoque de {item.get('nome')} baixo, restam {item['estoque']}."
        if not self._salvar(estado):
            return MSG_SALVAR_FALHOU
        return f"Venda registrada, senhor: {qtd} x {nome}, total {_reais(total)}.{aviso}"

    def comercio_caixa_do_dia(self) -> str:
        """Diz quanto a loja vendeu hoje e quantas vendas foram."""
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        hoje = self._agora().date().isoformat()
        vendas = [v for v in estado["vendas"] if str(v.get("data", "")).startswith(hoje)]
        total = round(sum(float(v.get("total", 0)) for v in vendas), 2)
        if not vendas:
            return "Nenhuma venda registrada hoje ainda, senhor."
        return f"Caixa de hoje, senhor: {_reais(total)} em {len(vendas)} venda(s)."

    def comercio_estoque(self) -> str:
        """Lista o estoque dos produtos e avisa o que está acabando."""
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        com_estoque = [p for p in estado["produtos"] if int(p.get("estoque", 0)) > 0]
        if not com_estoque:
            return "Nenhum produto com estoque controlado, senhor. Cadastre com a quantidade."
        itens = "; ".join(f"{p.get('nome')}: {p.get('estoque')}" for p in com_estoque[:30])
        baixos = [
            str(p.get("nome")) for p in com_estoque if int(p.get("estoque", 0)) <= ESTOQUE_BAIXO
        ]
        aviso = f" Estoque baixo: {', '.join(baixos)}." if baixos else ""
        return f"Estoque, senhor: {itens}.{aviso}"

    # -- WhatsApp ------------------------------------------------------------
    def comercio_resposta_whatsapp(self, assunto: str = "catalogo") -> str:
        """Gera um texto pronto para copiar e colar no WhatsApp do cliente.

        Args:
            assunto: "catalogo", "horario", "endereco" ou o nome de um produto.
        """
        estado = self._estado()
        if estado is None:
            return comercio.MSG_PLANO_INATIVO
        loja = estado["loja"]
        nome_loja = loja.get("nome") or "nossa loja"
        chave = _normalizar(assunto)
        if chave in ("horario", "horarios", "funcionamento"):
            horario = loja.get("horario") or "em horário comercial"
            texto = f"Olá! A {nome_loja} funciona {horario}. Posso ajudar?"
        elif chave in ("endereco", "localizacao", "onde"):
            endereco = loja.get("endereco") or "endereço a confirmar"
            texto = f"Olá! A {nome_loja} fica em {endereco}. Te esperamos!"
        elif chave in ("catalogo", "produtos", "precos", ""):
            if estado["produtos"]:
                linhas = "\n".join(
                    f"- {p.get('nome')}: {_reais(float(p.get('preco', 0)))}"
                    for p in estado["produtos"][:30]
                )
                texto = (
                    f"Olá! Segue o catálogo da {nome_loja}:\n{linhas}\nQuer agendar ou pedir algum?"
                )
            else:
                texto = f"Olá! Obrigado por chamar a {nome_loja}. Como posso ajudar?"
        else:
            produto = self._achar_produto(estado, assunto)
            if produto is None:
                return f"Não achei {(_texto(assunto, 60) or 'isso')} no catálogo, senhor."
            texto = (
                f"Olá! O {produto.get('nome')} custa {_reais(float(produto.get('preco', 0)))} "
                f"aqui na {nome_loja}. Quer que eu reserve um horário para você?"
            )
        return f"Texto pronto para copiar, senhor:\n{texto}"
