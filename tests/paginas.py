"""Páginas sintéticas com a estrutura das páginas do e-SAJ do TJCE baixadas em 20/12/2026.

Os nomes e números são inventados: as páginas reais trazem os nomes das partes.
"""

MENSAGEM = '<table><tr><td id="mensagemRetorno"><li>{}</li></td></tr></table>'


def movimentacao(data: str, descricao: str, detalhe: str = "", grau: str = "1") -> str:
    """Uma linha da tabela de movimentações.

    Args:
        data (str): Data no formato dd/mm/aaaa.
        descricao (str): Tipo da movimentação.
        detalhe (str): Texto em itálico abaixo do tipo.
        grau (str): "1" usa as classes do cpopg, "2" as do cposg5.

    Returns:
        str: O ``<tr>``.
    """

    sufixo = "" if grau == "1" else "Processo"
    return (
        f'<tr class="fundoClaro containerMovimentacao">'
        f'<td class="dataMovimentacao{sufixo}">{data}</td><td></td>'
        f'<td class="descricaoMovimentacao{sufixo}">{descricao}<br/>'
        f'<span style="font-style: italic;">{detalhe}</span></td></tr>'
    )


PARTES = (
    '<table id="tableTodasPartes">'
    '<tr><td><span class="tipoDeParticipacao">Requerente&nbsp;</span></td>'
    '<td class="nomeParteEAdvogado">Fulano de Tal<br/><span>Advogado:</span> Beltrana Souza</td></tr>'
    '<tr><td><span class="tipoDeParticipacao">Requerido&nbsp;</span></td>'
    '<td class="nomeParteEAdvogado">Empresa Exemplo Ltda</td></tr>'
    "</table>"
)


def pagina_processo(
    movimentos: str | None = None,
    partes: str = PARTES,
    classe: str = '<div id="classeProcesso"><span>Procedimento Comum Cível</span></div>',
    grau: str = "1",
) -> str:
    """Página de processo do e-SAJ.

    Args:
        movimentos (str | None): Conteúdo do ``tbody`` de movimentações; None tira a tabela.
        partes (str): Tabela de partes.
        classe (str): Bloco da classe.
        grau (str): "1" ou "2".

    Returns:
        str: O HTML.
    """

    juiz = (
        '<span id="juizProcesso">Juíza Exemplo</span>'
        if grau == "1"
        else '<div id="relatorProcesso">RELATOR EXEMPLO</div>'
    )
    tabela = (
        "" if movimentos is None else f'<table><tbody id="tabelaTodasMovimentacoes">{movimentos}</tbody></table>'
    )
    return (
        "<html><body>"
        f'{classe}<div id="assuntoProcesso"><span>Indenização por Dano Material</span></div>'
        f'<div id="areaProcesso"><span>Cível</span></div>{juiz}'
        '<div id="dataHoraDistribuicaoProcesso">03/01/2023 às 16:00 - Sorteio</div>'
        '<div id="valorAcaoProcesso">R$         22.950,00</div>'
        f"{partes}{tabela}</body></html>"
    )


MOVIMENTOS_1G = movimentacao("16/08/2022", "Juntada de Ofício", "Nº Protocolo: WEB1") + movimentacao(
    "02/05/2018", "Distribuído por Sorteio"
)

INCIDENTE = (
    '<span class="unj-label">Recurso</span><div><span class="unj-larger">'
    "Embargos de Declaração Criminal (0000001-00.2020.8.06.0001)</span></div>"
)

BUSCA_2G_DOIS = (
    '<ul><li><input id="processoSelecionado" name="processoSelecionado" type="radio" value="P1"/> Principal</li>'
    '<li><input id="processoSelecionado" name="processoSelecionado" type="radio" value="P2"/> Embargos</li></ul>'
)
