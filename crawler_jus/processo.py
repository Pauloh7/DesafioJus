from datetime import datetime


class Processo:
    """Dados de um processo em um grau, como o e-SAJ mostra."""

    def __init__(
        self,
        npu: str,
        grau: str,
        juiz: str,
        assunto: str,
        classe: str,
        area: str,
        data_distribuicao: str,
        valor_da_acao: str,
        partes: list[list],
        movimentos: list[list[datetime | str]],
    ) -> None:
        """Guarda os dados lidos da página.

        Args:
            npu (str): Número do processo, só com dígitos.
            grau (str): "1" ou "2".
            juiz (str): Juiz (1º grau) ou relator (2º grau); vazio se a página não mostra.
            assunto (str): Assunto.
            classe (str): Classe.
            area (str): Área.
            data_distribuicao (str): Data e forma da distribuição, como na página.
            valor_da_acao (str): Valor da ação, como na página; vazio se ela não mostra.
            partes (list[list]): ``[tipo, nome, [advogados]]`` por parte.
            movimentos (list[list[datetime | str]]): ``[data, descrição]`` por movimentação.
        """

        self.npu = npu
        self.grau = grau
        self.juiz = juiz
        self.assunto = assunto
        self.classe = classe
        self.area = area
        self.data_distribuicao = data_distribuicao
        self.valor_da_acao = valor_da_acao
        self.partes = partes
        self.movimentacoes = movimentos
