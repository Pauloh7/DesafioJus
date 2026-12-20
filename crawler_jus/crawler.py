import asyncio
import logging
import re
from datetime import datetime

from bs4 import BeautifulSoup as bs
from bs4 import Tag
from curl_cffi.requests import AsyncSession
from curl_cffi.requests.exceptions import RequestException
from tenacity import (
    retry,
    retry_if_exception_type,
    wait_fixed,
    stop_after_attempt,
)

from crawler_jus.processo import Processo
from crawler_jus.util import (
    extract_tribunal,
    formatar_npu,
    remove_blank_space,
    remove_special_characters,
)


logger = logging.getLogger()

TRIBUNAIS = {
    "02": "https://www2.tjal.jus.br",
    "06": "https://esaj.tjce.jus.br",
}
"""Raiz do e-SAJ de cada tribunal, pelo código do tribunal no número do processo (TR)."""

MENSAGEM_NAO_ENCONTRADO = "Não existem informações disponíveis para os parâmetros informados."
"""Mensagem do e-SAJ para processo inexistente, a mesma no 1º e no 2º grau (TJCE, 20/12/2026)."""

MENSAGEM_CONSULTA_SIMULTANEA = "Foram identificadas multiplas consultas simultâneas."
"""Mensagem do e-SAJ quando a mesma sessão faz duas consultas ao mesmo tempo (TJCE, 20/12/2026)."""

MENSAGEM_SEM_MOVIMENTACOES = "Não há Movimentações para este processo."
"""Texto da tabela de movimentações quando o processo não tem nenhuma."""

CLASSES_MOVIMENTACAO = (
    ("dataMovimentacao", "descricaoMovimentacao"),
    ("dataMovimentacaoProcesso", "descricaoMovimentacaoProcesso"),
)
"""Classes das células de data e descrição: 1º grau (cpopg) e 2º grau (cposg5)."""


class ConsultaNaoReconhecida(Exception):
    """O e-SAJ respondeu uma página que não é nem o processo nem a mensagem de inexistente."""


class ConsultaSimultanea(Exception):
    """O e-SAJ recusou a consulta por haver outra em andamento na mesma sessão."""


ERROS_PARA_REPETIR = (RequestException, ConsultaSimultanea)
"""Falhas passageiras: a consulta é repetida, as demais vão direto para quem chamou."""


def _mensagem_retorno(pagina: bs) -> str | None:
    """Lê a mensagem de retorno do e-SAJ, se a página tiver uma.

    Args:
        pagina (bs): Página do e-SAJ.

    Returns:
        str | None: Texto da mensagem, sem espaços sobrando.
    """

    mensagem = pagina.find("td", id="mensagemRetorno")
    return remove_blank_space(mensagem.get_text(" ")) if mensagem else None


def _processo_inexistente(pagina: bs) -> bool:
    """Diz se a página é a resposta do e-SAJ para processo inexistente.

    Só a mensagem exata de inexistente conta. Outra mensagem (por exemplo, "Não foi
    possível validar o seu acesso a esse recurso") é erro, não ausência do processo.

    Args:
        pagina (bs): Página do e-SAJ.

    Returns:
        bool: True para a mensagem de inexistente, False se não há mensagem.

    Raises:
        ConsultaSimultanea: O e-SAJ recusou por haver outra consulta em andamento.
        ConsultaNaoReconhecida: A página trouxe outra mensagem.
    """

    mensagem = _mensagem_retorno(pagina)
    if mensagem is None:
        return False
    if mensagem == MENSAGEM_NAO_ENCONTRADO:
        return True
    if mensagem == MENSAGEM_CONSULTA_SIMULTANEA:
        raise ConsultaSimultanea(mensagem)
    raise ConsultaNaoReconhecida(f"mensagem do e-SAJ: {mensagem}")


def _texto(celula: Tag | None) -> str:
    """Texto de uma célula sem espaços sobrando, ou vazio se ela não existe.

    Args:
        celula (Tag | None): Elemento da página.

    Returns:
        str: O texto.
    """

    return celula.get_text(strip=True) if celula is not None else ""


def _classe(pagina: bs) -> str | None:
    """Lê a classe do processo.

    No processo principal ela está em ``classeProcesso``. Num incidente do 2º grau
    (por exemplo, embargos de declaração) a página não tem esse campo: a classe vem no
    cabeçalho "Recurso", seguida do número do processo entre parênteses.

    Args:
        pagina (bs): Página do processo.

    Returns:
        str | None: A classe, ou None se a página não tem nenhum dos dois.
    """

    classe = pagina.find(id="classeProcesso")
    if classe is not None:
        return classe.get_text(strip=True)
    for rotulo in pagina.find_all("span", class_="unj-label"):
        if rotulo.get_text(strip=True) != "Recurso":
            continue
        cabecalho = rotulo.find_next("span", class_="unj-larger")
        if cabecalho is not None:
            return re.sub(r"\s*\([\d.\-]+\)$", "", remove_blank_space(cabecalho.get_text(" ")))
    return None


class Crawler:
    """
    Robo que extrai dados de processos do e-SAJ do TJAL e do TJCE, no 1º e no 2º grau.

    Attributes:
        client (AsyncSession): Sessão HTTP compartilhada entre as consultas.
    """

    def __init__(self) -> None:
        """Abre a sessão HTTP."""

        self.client = AsyncSession(
            impersonate="chrome120",
            timeout=30,
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
            },
        )

    async def aclose(self) -> None:
        """Fecha a sessão HTTP."""

        await self.client.close()

    async def _pagina(self, url: str, params: dict[str, str] | None = None) -> bs:
        """Baixa uma página e falha em status HTTP de erro.

        Args:
            url (str): Endereço.
            params (dict[str, str] | None): Parâmetros da query string.

        Returns:
            bs: A página.
        """

        resposta = await self.client.get(url, params=params)
        resposta.raise_for_status()
        return bs(resposta.text, features="html.parser")

    @staticmethod
    def _raiz(tribunal: str) -> str:
        """Raiz do e-SAJ do tribunal.

        Args:
            tribunal (str): Código do tribunal no número do processo.

        Returns:
            str: URL raiz.

        Raises:
            ValueError: Tribunal não atendido.
        """

        if tribunal not in TRIBUNAIS:
            raise ValueError(f"tribunal {tribunal} não atendido")
        return TRIBUNAIS[tribunal]

    @retry(
        retry=retry_if_exception_type(ERROS_PARA_REPETIR),
        wait=wait_fixed(3),
        stop=stop_after_attempt(4),
        reraise=True,
    )
    async def send_request_primeiro_grau(self, npu: str, tribunal: str) -> Processo | None:
        """Consulta o processo no 1º grau.

        Segue o caminho da tela de consulta: abre ``open.do`` e busca em ``search.do``,
        que redireciona para a página do processo. Chamar ``show.do`` direto com o
        número devolve "Não foi possível validar o seu acesso a esse recurso".

        Args:
            npu (str): Número do processo, só com dígitos.
            tribunal (str): Código do tribunal.

        Returns:
            Processo | None: O processo, ou None se o e-SAJ disse que ele não existe.
        """

        raiz = self._raiz(tribunal)
        numero = formatar_npu(npu)
        await self._pagina(f"{raiz}/cpopg/open.do")
        pagina = await self._pagina(
            f"{raiz}/cpopg/search.do",
            params={
                "conversationId": "",
                "cbPesquisa": "NUMPROC",
                "numeroDigitoAnoUnificado": numero[:15],
                "foroNumeroUnificado": npu[16:],
                "dadosConsulta.valorConsultaNuUnificado": numero,
                "dadosConsulta.valorConsulta": "",
                "dadosConsulta.tipoNuProcesso": "UNIFICADO",
            },
        )
        if _processo_inexistente(pagina):
            return None
        return self.extract_processo_info(pagina, npu, "1")

    @retry(
        retry=retry_if_exception_type(ERROS_PARA_REPETIR),
        wait=wait_fixed(3),
        stop=stop_after_attempt(4),
        reraise=True,
    )
    async def send_request_segundo_grau(self, npu: str, tribunal: str) -> list[Processo]:
        """Consulta o processo no 2º grau.

        Quando o número tem mais de um processo no 2º grau (o recurso e, por exemplo,
        embargos de declaração), a busca lista todos, cada um com seu código interno
        (``processoSelecionado``), e cada página sai de ``show.do``. Com um só, a busca
        já abre a página dele.

        Args:
            npu (str): Número do processo, só com dígitos.
            tribunal (str): Código do tribunal.

        Returns:
            list[Processo]: Os processos do 2º grau; vazia se o e-SAJ disse que não há nenhum.

        Raises:
            ConsultaNaoReconhecida: A busca não trouxe nem processo nem a mensagem de inexistente.
        """

        raiz = self._raiz(tribunal)
        pagina = await self._pagina(
            f"{raiz}/cposg5/search.do",
            params={
                "paginaConsulta": "0",
                "cbPesquisa": "NUMPROC",
                "dePesquisaNuUnificado": "UNIFICADO",
                "dePesquisa": npu,
            },
        )
        if _processo_inexistente(pagina):
            return []

        codigos = [i.get("value") for i in pagina.find_all("input", id="processoSelecionado")]
        if not codigos:
            return [self.extract_processo_info(pagina, npu, "2")]
        if not all(codigos):
            raise ConsultaNaoReconhecida("processo do 2º grau sem código na lista da busca")

        processos = []
        for codigo in codigos:
            detalhe = await self._pagina(f"{raiz}/cposg5/show.do", params={"processo.codigo": codigo})
            processos.append(self.extract_processo_info(detalhe, npu, "2"))
        return processos

    def extract_partes(self, pagina: bs) -> list[list]:
        """Lê as partes e seus advogados.

        Usa a tabela com todas as partes quando ela existe; senão, a das principais.

        Args:
            pagina (bs): Página do processo.

        Returns:
            list[list]: ``[tipo, nome, [advogados]]`` por parte.

        Raises:
            ConsultaNaoReconhecida: A página não tem tabela de partes ou ela veio vazia.
        """

        tabela = pagina.find("table", {"id": "tableTodasPartes"}) or pagina.find(
            "table", {"id": "tablePartesPrincipais"}
        )
        if tabela is None:
            raise ConsultaNaoReconhecida("página sem tabela de partes")

        partes_list = []
        for tr in tabela.find_all("tr"):
            td = tr.find_all("td")
            if len(td) == 0:
                continue
            if len(td) != 2:
                raise ConsultaNaoReconhecida(f"linha de partes com {len(td)} células")
            tipo_parte = remove_special_characters(td[0].get_text(" ", strip=True))
            nome_parte = remove_special_characters(str(td[1].next))
            lista_advogados = [
                "Advogado(a): " + remove_special_characters(str(span.next_sibling))
                for span in td[1].find_all("span")
            ]
            partes_list.append([tipo_parte, nome_parte, lista_advogados])

        if not partes_list:
            raise ConsultaNaoReconhecida("tabela de partes sem nenhuma parte")
        return partes_list

    def extract_movimentos(self, pagina: bs) -> list[list]:
        """Lê todas as movimentações do processo.

        Lê as linhas de ``tabelaTodasMovimentacoes`` com as classes do 1º ou do 2º grau.
        A lista só sai vazia com a mensagem de que o processo não tem movimentações;
        uma linha que não dá para ler é erro, para não devolver uma lista incompleta.

        Args:
            pagina (bs): Página do processo.

        Returns:
            list[list]: ``[data, descrição]`` por movimentação, na ordem da página.

        Raises:
            ConsultaNaoReconhecida: Tabela ausente sem a mensagem, ou linha fora do formato.
        """

        tabela = pagina.find("tbody", {"id": "tabelaTodasMovimentacoes"})
        if tabela is None:
            textos = {remove_blank_space(t) for t in pagina.find_all(string=True)}
            if MENSAGEM_SEM_MOVIMENTACOES in textos:
                return []
            raise ConsultaNaoReconhecida("página sem tabela de movimentações")

        movimentos = []
        linhas = tabela.find_all("tr")
        for linha in linhas:
            celulas = next(
                (
                    (linha.find("td", class_=data), linha.find("td", class_=descricao))
                    for data, descricao in CLASSES_MOVIMENTACAO
                    if linha.find("td", class_=data) is not None
                ),
                (None, None),
            )
            celula_data, celula_descricao = celulas
            if celula_data is None or celula_descricao is None:
                if remove_blank_space(linha.get_text(" ")) == MENSAGEM_SEM_MOVIMENTACOES and len(linhas) == 1:
                    return []
                raise ConsultaNaoReconhecida("linha de movimentação fora do formato")

            data = datetime.strptime(remove_blank_space(celula_data.get_text(" ")), "%d/%m/%Y")
            link = celula_descricao.find("a")
            tipo_movimento = remove_blank_space(
                link.get_text(" ") if link else str(celula_descricao.contents[0])
            )
            detalhe = celula_descricao.find("span")
            texto_movimento = remove_blank_space(detalhe.get_text(" ")) if detalhe else ""
            movimento_completo = f"{tipo_movimento} {texto_movimento}".strip()
            if not movimento_completo:
                raise ConsultaNaoReconhecida("movimentação sem descrição")
            movimentos.append([data, movimento_completo])

        if not movimentos:
            raise ConsultaNaoReconhecida("tabela de movimentações sem linhas")
        return movimentos

    def extract_processo_info(self, pagina: bs, npu: str, grau: str) -> Processo:
        """Lê os dados do processo da página.

        Args:
            pagina (bs): Página do processo.
            npu (str): Número do processo.
            grau (str): "1" ou "2".

        Returns:
            Processo: Os dados lidos.

        O campo ``juiz`` traz o juiz no 1º grau e o relator no 2º.

        Raises:
            ConsultaNaoReconhecida: A página não tem a classe do processo.
        """

        classe = _classe(pagina)
        if not classe:
            raise ConsultaNaoReconhecida(f"página do {grau}º grau sem os dados do processo")

        return Processo(
            npu,
            grau,
            _texto(pagina.find(id="juizProcesso") or pagina.find(id="relatorProcesso")),
            _texto(pagina.find(id="assuntoProcesso")),
            classe,
            _texto(pagina.find(id="areaProcesso")),
            _texto(pagina.find(id="dataHoraDistribuicaoProcesso")),
            _texto(pagina.find(id="valorAcaoProcesso")).replace(" ", ""),
            self.extract_partes(pagina),
            self.extract_movimentos(pagina),
        )


async def main() -> None:
    """Consulta um processo do TJCE nos dois graus e imprime o resultado."""

    robo = Crawler()
    try:
        npu = "00703379120088060001"
        tribunal = extract_tribunal(npu)

        primeiro = await robo.send_request_primeiro_grau(npu, tribunal)
        print(primeiro.__dict__ if primeiro else None)

        for segundo in await robo.send_request_segundo_grau(npu, tribunal):
            print(segundo.__dict__)

    finally:
        await robo.aclose()


if __name__ == "__main__":
    asyncio.run(main())
