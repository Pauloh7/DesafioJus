import logging
from api import schema
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from crawler_jus.crawler import Crawler
from crawler_jus.util import extract_tribunal, valida_npu, remove_special_characters


logger = logging.getLogger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Abre o crawler na subida da API e fecha a sessão HTTP na saída."""

    crawler = Crawler()
    app.state.crawler = crawler

    yield

    await crawler.aclose()


app = FastAPI(lifespan=lifespan)


@app.post("/search_npu/")
async def search_npu(cliente: schema.ClienteInput) -> list[dict]:
    """Parte da api que recebe o post com dados do processo e executa chamada para extração dos dados
    Args:
        cliente (schema.ClienteInput): Json com numero do processo
    Returns:
        list[dict]: Um dicionário por processo encontrado (1º grau e cada processo do 2º grau)
    Raises:
        HTTPException: Erro de processamento na requisição
    """

    try:
        crawler: Crawler = app.state.crawler
        npu = remove_special_characters(cliente.npu)
        tribunal = extract_tribunal(npu)
        if tribunal not in ("02", "06"):
            raise HTTPException(
                status_code=404,
                detail="O número de processo apresentado não possui tribunal valido",
            )

        if not valida_npu(npu):
            raise HTTPException(
                status_code=400,
                detail="Número do processo inválido",
            )

        # Um grau de cada vez: o e-SAJ recusa duas consultas simultâneas da mesma sessão.
        primeiro_grau = await crawler.send_request_primeiro_grau(npu, tribunal)
        segundo_grau = await crawler.send_request_segundo_grau(npu, tribunal)

        results = [primeiro_grau.__dict__] if primeiro_grau else []
        results.extend(processo.__dict__ for processo in segundo_grau)

        if not results:
            raise HTTPException(
                status_code=404, detail="Nenhum processo encontrado"
            )

        return results

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(e)
        raise HTTPException(status_code=500, detail="Erro ao processar a requisição.")
