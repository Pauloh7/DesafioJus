from datetime import datetime

import pytest
from bs4 import BeautifulSoup

from crawler_jus import crawler as modulo
from crawler_jus.crawler import ConsultaNaoReconhecida, ConsultaSimultanea, Crawler
from crawler_jus.util import extract_tribunal, formatar_npu, valida_npu
from tests import paginas

NPU = "00703379120088060001"
"""Número de processo do TJCE usado como exemplo no código original."""


def _sopa(html: str) -> BeautifulSoup:
    """Monta a página como o crawler monta.

    Args:
        html (str): HTML.

    Returns:
        BeautifulSoup: A página.
    """

    return BeautifulSoup(html, features="html.parser")


class CrawlerFalso(Crawler):
    """Crawler que responde com páginas fixas por endereço, sem rede."""

    def __init__(self, respostas: dict[str, list[str]]) -> None:
        """Guarda as respostas.

        Args:
            respostas (dict[str, list[str]]): Fim do endereço → páginas, na ordem em que saem.
        """

        self.respostas = respostas
        self.chamadas: list[tuple[str, dict | None]] = []

    async def _pagina(self, url: str, params: dict[str, str] | None = None) -> BeautifulSoup:
        """Devolve a próxima página cadastrada para o endereço."""

        self.chamadas.append((url, params))
        fim = next(chave for chave in self.respostas if url.endswith(chave))
        return _sopa(self.respostas[fim].pop(0))


@pytest.fixture(autouse=True)
def sem_espera(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tira a espera entre as tentativas para os testes não demorarem."""

    for nome in ("send_request_primeiro_grau", "send_request_segundo_grau"):
        metodo = getattr(modulo.Crawler, nome)
        monkeypatch.setattr(metodo.retry, "sleep", _nao_dorme)


async def _nao_dorme(_segundos: float) -> None:
    """Substitui o ``asyncio.sleep`` do tenacity."""


class TestUtil:
    def test_npu_valido_e_invalido(self) -> None:
        assert valida_npu(NPU)
        assert valida_npu("0070337-91.2008.8.06.0001")
        assert not valida_npu("0070337-92.2008.8.06.0001")
        assert not valida_npu("123")
        assert not valida_npu("0070337-9A.2008.8.06.0001")

    def test_tribunal_e_formato(self) -> None:
        assert extract_tribunal("0070337-91.2008.8.06.0001") == "06"
        assert formatar_npu(NPU) == "0070337-91.2008.8.06.0001"


class TestLeitura:
    def test_processo_primeiro_grau(self) -> None:
        processo = Crawler.extract_processo_info(
            Crawler.__new__(Crawler), _sopa(paginas.pagina_processo(paginas.MOVIMENTOS_1G)), NPU, "1"
        )
        assert processo.classe == "Procedimento Comum Cível"
        assert processo.juiz == "Juíza Exemplo"
        assert processo.valor_da_acao == "R$22.950,00"
        assert processo.partes == [
            ["Requerente", "Fulano de Tal", ["Advogado(a): Beltrana Souza"]],
            ["Requerido", "Empresa Exemplo Ltda", []],
        ]
        assert processo.movimentacoes == [
            [datetime(2022, 8, 16), "Juntada de Ofício Nº Protocolo: WEB1"],
            [datetime(2018, 5, 2), "Distribuído por Sorteio"],
        ]

    def test_incidente_do_segundo_grau(self) -> None:
        """Incidente não tem ``classeProcesso``: a classe vem do cabeçalho "Recurso"."""

        html = paginas.pagina_processo(
            paginas.movimentacao("15/02/2018", "Remessa", grau="2"), classe=paginas.INCIDENTE, grau="2"
        )
        processo = Crawler.extract_processo_info(Crawler.__new__(Crawler), _sopa(html), NPU, "2")
        assert processo.classe == "Embargos de Declaração Criminal"
        assert processo.juiz == "RELATOR EXEMPLO"
        assert processo.movimentacoes == [[datetime(2018, 2, 15), "Remessa"]]

    def test_sem_movimentacoes_so_com_a_mensagem(self) -> None:
        html = paginas.pagina_processo(f"<tr><td>{modulo.MENSAGEM_SEM_MOVIMENTACOES}</td></tr>")
        processo = Crawler.extract_processo_info(Crawler.__new__(Crawler), _sopa(html), NPU, "1")
        assert processo.movimentacoes == []

    @pytest.mark.parametrize(
        "html",
        [
            pytest.param(paginas.pagina_processo(None), id="sem tabela de movimentações"),
            pytest.param(paginas.pagina_processo(""), id="tabela de movimentações vazia"),
            pytest.param(
                paginas.pagina_processo(paginas.MOVIMENTOS_1G.replace('class="dataMovimentacao"', "", 1)),
                id="primeira linha sem a classe da data",
            ),
            pytest.param(
                paginas.pagina_processo(
                    paginas.MOVIMENTOS_1G + '<tr><td class="dataMovimentacao">01/01/2018</td></tr>'
                ),
                id="última linha sem descrição",
            ),
            pytest.param(
                paginas.pagina_processo(paginas.MOVIMENTOS_1G.replace("02/05/2018", "")),
                id="última linha sem data",
            ),
            pytest.param(paginas.pagina_processo(paginas.MOVIMENTOS_1G, partes=""), id="sem tabela de partes"),
            pytest.param(
                paginas.pagina_processo(paginas.MOVIMENTOS_1G, partes='<table id="tableTodasPartes"></table>'),
                id="tabela de partes vazia",
            ),
            pytest.param(paginas.pagina_processo(paginas.MOVIMENTOS_1G, classe=""), id="sem classe"),
            pytest.param("<html><body>manutenção</body></html>", id="página desconhecida"),
        ],
    )
    def test_pagina_fora_do_formato_e_erro(self, html: str) -> None:
        """Nenhuma página incompleta sai como processo com lista parcial."""

        with pytest.raises((ConsultaNaoReconhecida, ValueError)):
            Crawler.extract_processo_info(Crawler.__new__(Crawler), _sopa(html), NPU, "1")


class TestConsulta:
    async def test_inexistente_nos_dois_graus(self) -> None:
        nao_existe = paginas.MENSAGEM.format(modulo.MENSAGEM_NAO_ENCONTRADO)
        robo = CrawlerFalso(
            {"cpopg/open.do": ["<html></html>"], "cpopg/search.do": [nao_existe], "cposg5/search.do": [nao_existe]}
        )
        assert await robo.send_request_primeiro_grau(NPU, "06") is None
        assert await robo.send_request_segundo_grau(NPU, "06") == []

    async def test_outra_mensagem_e_erro(self) -> None:
        """Só a mensagem exata de inexistente vira "não encontrado"."""

        recusa = paginas.MENSAGEM.format("Não foi possível validar o seu acesso a esse recurso.")
        robo = CrawlerFalso({"cpopg/open.do": ["<html></html>"], "cpopg/search.do": [recusa]})
        with pytest.raises(ConsultaNaoReconhecida):
            await robo.send_request_primeiro_grau(NPU, "06")

    async def test_consulta_simultanea_e_repetida(self) -> None:
        simultanea = paginas.MENSAGEM.format(modulo.MENSAGEM_CONSULTA_SIMULTANEA)
        robo = CrawlerFalso(
            {
                "cpopg/open.do": ["<html></html>"] * 2,
                "cpopg/search.do": [simultanea, paginas.pagina_processo(paginas.MOVIMENTOS_1G)],
            }
        )
        processo = await robo.send_request_primeiro_grau(NPU, "06")
        assert processo.classe == "Procedimento Comum Cível"

    async def test_consulta_simultanea_sempre_e_erro(self) -> None:
        simultanea = paginas.MENSAGEM.format(modulo.MENSAGEM_CONSULTA_SIMULTANEA)
        robo = CrawlerFalso({"cpopg/open.do": ["<html></html>"] * 4, "cpopg/search.do": [simultanea] * 4})
        with pytest.raises(ConsultaSimultanea):
            await robo.send_request_primeiro_grau(NPU, "06")

    async def test_segundo_grau_com_dois_processos(self) -> None:
        """A busca lista o recurso e os embargos: os dois voltam, cada um da sua página."""

        principal = paginas.pagina_processo(paginas.movimentacao("14/05/2020", "Remessa", grau="2"), grau="2")
        embargos = paginas.pagina_processo(
            paginas.movimentacao("15/02/2018", "Juntada", grau="2"), classe=paginas.INCIDENTE, grau="2"
        )
        robo = CrawlerFalso({"cposg5/search.do": [paginas.BUSCA_2G_DOIS], "cposg5/show.do": [principal, embargos]})
        processos = await robo.send_request_segundo_grau(NPU, "06")
        assert [p.classe for p in processos] == ["Procedimento Comum Cível", "Embargos de Declaração Criminal"]
        assert [c[1] for c in robo.chamadas[1:]] == [{"processo.codigo": "P1"}, {"processo.codigo": "P2"}]

    async def test_segundo_grau_com_um_processo_abre_direto(self) -> None:
        pagina = paginas.pagina_processo(paginas.movimentacao("14/05/2020", "Remessa", grau="2"), grau="2")
        robo = CrawlerFalso({"cposg5/search.do": [pagina]})
        processos = await robo.send_request_segundo_grau(NPU, "06")
        assert len(processos) == 1 and len(robo.chamadas) == 1

    async def test_segundo_grau_com_um_processo_ilegivel_e_erro(self) -> None:
        """Se um dos processos listados não dá para ler, nenhum volta (sem resposta parcial)."""

        principal = paginas.pagina_processo(paginas.movimentacao("14/05/2020", "Remessa", grau="2"), grau="2")
        robo = CrawlerFalso(
            {"cposg5/search.do": [paginas.BUSCA_2G_DOIS] * 4, "cposg5/show.do": [principal, "<html></html>"] * 4}
        )
        with pytest.raises(ConsultaNaoReconhecida):
            await robo.send_request_segundo_grau(NPU, "06")

    async def test_tribunal_nao_atendido(self) -> None:
        with pytest.raises(ValueError):
            await CrawlerFalso({}).send_request_primeiro_grau(NPU, "26")
