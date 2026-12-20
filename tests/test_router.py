import pytest
from fastapi.testclient import TestClient

from api.router import app
from crawler_jus.crawler import ConsultaNaoReconhecida
from crawler_jus.processo import Processo

NPU = "0070337-91.2008.8.06.0001"


class CrawlerFixo:
    """Crawler com respostas fixas, para testar só a rota."""

    def __init__(self, primeiro: Processo | None = None, segundo: list[Processo] | None = None, erro: bool = False):
        """Guarda as respostas.

        Args:
            primeiro (Processo | None): Resposta do 1º grau.
            segundo (list[Processo] | None): Resposta do 2º grau.
            erro (bool): O 2º grau falha.
        """

        self.primeiro, self.segundo, self.erro = primeiro, segundo or [], erro

    async def send_request_primeiro_grau(self, npu: str, tribunal: str) -> Processo | None:
        return self.primeiro

    async def send_request_segundo_grau(self, npu: str, tribunal: str) -> list[Processo]:
        if self.erro:
            raise ConsultaNaoReconhecida("página desconhecida")
        return self.segundo

    async def aclose(self) -> None:
        """Nada a fechar."""


def _processo(grau: str) -> Processo:
    """Processo mínimo do grau pedido."""

    return Processo("00703379120088060001", grau, "", "", f"classe {grau}", "", "", "", [], [])


@pytest.fixture
def cliente() -> TestClient:
    """Cliente da API (a subida cria o crawler real, trocado em cada teste)."""

    with TestClient(app) as c:
        yield c


def _post(cliente: TestClient, crawler: CrawlerFixo, npu: str = NPU) -> tuple[int, object]:
    """Chama a rota com o crawler dado."""

    app.state.crawler = crawler
    resposta = cliente.post("/search_npu/", json={"npu": npu})
    return resposta.status_code, resposta.json()


def test_devolve_os_dois_graus(cliente: TestClient) -> None:
    status, corpo = _post(cliente, CrawlerFixo(_processo("1"), [_processo("2"), _processo("2")]))
    assert status == 200
    assert [p["grau"] for p in corpo] == ["1", "2", "2"]


def test_nenhum_processo(cliente: TestClient) -> None:
    assert _post(cliente, CrawlerFixo()) == (404, {"detail": "Nenhum processo encontrado"})


def test_falha_num_grau_e_erro_mesmo_com_o_outro(cliente: TestClient) -> None:
    """Um grau lido e o outro não: erro, não uma resposta só com metade."""

    status, _ = _post(cliente, CrawlerFixo(_processo("1"), erro=True))
    assert status == 500


def test_numero_invalido(cliente: TestClient) -> None:
    assert _post(cliente, CrawlerFixo(), "0070337-92.2008.8.06.0001")[0] == 400


def test_tribunal_nao_atendido(cliente: TestClient) -> None:
    assert _post(cliente, CrawlerFixo(), "0070337-91.2008.8.26.0001")[0] == 404
