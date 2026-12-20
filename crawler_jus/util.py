import re


def remove_blank_space(txt: str) -> str:
    """Troca qualquer sequência de espaços, quebras de linha e tabulações por um espaço.

    Args:
        txt (str): Texto de entrada.

    Returns:
        str: Texto sem espaços sobrando.
    """

    return " ".join(txt.split())


def remove_special_characters(texto: str) -> str:
    """Remove pontuação e símbolos e junta espaços repetidos.

    Args:
        texto (str): Texto de entrada.

    Returns:
        str: Texto sem pontuação.
    """

    texto_corrigido = re.sub(r"[\\\/,;<>\.\?\/\!\*\-\+\_\=\@\#%:\(\)]+", "", texto)
    texto_corrigido = re.sub(r"\s{2,}", " ", texto_corrigido)
    return texto_corrigido.strip()


def extract_tribunal(npu: str) -> str:
    """Lê o código do tribunal (TR) do número do processo.

    No formato NNNNNNN-DD.AAAA.J.TR.OOOO, o TR são os dois dígitos antes do foro.

    Args:
        npu (str): Número do processo, com ou sem pontuação.

    Returns:
        str: Código do tribunal, por exemplo "02" (TJAL) ou "06" (TJCE).
    """

    return remove_special_characters(npu)[-6:-4]


def formatar_npu(npu: str) -> str:
    """Escreve o número do processo no formato NNNNNNN-DD.AAAA.J.TR.OOOO.

    Args:
        npu (str): Número do processo com 20 dígitos, com ou sem pontuação.

    Returns:
        str: O número formatado.
    """

    n = remove_special_characters(npu)
    return f"{n[:7]}-{n[7:9]}.{n[9:13]}.{n[13]}.{n[14:16]}.{n[16:]}"


def valida_npu(npu: str) -> bool:
    """Confere o dígito verificador do número do processo (Módulo 97, Base 10, ISO 7064).

    Args:
        npu (str): Número do processo, com ou sem pontuação.

    Returns:
        bool: True se o número tem 20 dígitos e o dígito verificador confere.
    """

    npu = npu.replace(".", "").replace("-", "")
    if len(npu) != 20 or not npu.isdigit():
        return False
    npu_sem_digito_verificador = npu[:7] + npu[9:]
    digito_verificador = 98 - ((int(npu_sem_digito_verificador) * 100) % 97)
    return int(npu[7:9]) == digito_verificador
