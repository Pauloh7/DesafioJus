# DesafioJus

Desafio técnico: crawler de processos do TJAL e do TJCE no e-SAJ, no 1º e no 2º grau, com uma API FastAPI que busca pelo número CNJ do processo.

## O que a API devolve

`POST /search_npu/` com `{"npu": "0070337-91.2008.8.06.0001"}` (com ou sem pontuação) devolve uma lista com um item por processo encontrado:

- o processo do 1º grau, se houver;
- cada processo do 2º grau com esse número. Pode haver mais de um: o recurso e, por exemplo, embargos de declaração.

Cada item traz `npu`, `grau`, `classe`, `assunto`, `area`, `juiz` (o juiz no 1º grau, o relator no 2º), `data_distribuicao`, `valor_da_acao`, `partes` (`[tipo, nome, [advogados]]`) e `movimentacoes` (`[data, descrição]`, da mais recente para a mais antiga, como na página). Juiz e valor vêm vazios quando a página do processo não os mostra.

| Situação | Resposta |
|---|---|
| Processo encontrado em algum grau | 200 com a lista |
| O e-SAJ responde "Não existem informações disponíveis para os parâmetros informados." nos dois graus | 404 `Nenhum processo encontrado` |
| Dígito verificador errado | 400 |
| Tribunal diferente de TJAL (02) e TJCE (06) | 404 |
| Qualquer outra página: outra mensagem do e-SAJ, processo com acesso restrito, tabela de partes ou de movimentações ausente ou fora do formato, falha de rede | 500 |

Só a mensagem exata de processo inexistente vira 404. Página que não dá para ler inteira é erro, para a API nunca devolver um processo com movimentações ou partes faltando.

## Como funciona

- `crawler_jus/crawler.py`: consultas com `curl_cffi` (impressão TLS de um Chrome) e leitura com BeautifulSoup.
  - **1º grau:** abre `cpopg/open.do` e busca em `cpopg/search.do`, como a tela de consulta faz. Chamar `cpopg/show.do` direto com o número devolve "Não foi possível validar o seu acesso a esse recurso".
  - **2º grau:** busca em `cposg5/search.do`. Com um processo, a busca já abre a página dele. Com mais de um, ela lista os códigos internos, e cada página sai de `cposg5/show.do`.
  - Falha de rede e a recusa "Foram identificadas multiplas consultas simultâneas." são repetidas até 4 vezes.
- `api/router.py`: valida o número (Módulo 97, ISO 7064) e consulta um grau de cada vez, porque o e-SAJ recusa duas consultas simultâneas da mesma sessão.

## Testado em 20/12/2026

**TJCE, ao vivo, pela API.** No primeiro processo, as três contagens de movimentações batem com as linhas `<tr>` da tabela no HTML baixado do e-SAJ, contadas sem o BeautifulSoup:

| Processo | Resultado |
|---|---|
| 0070337-91.2008.8.06.0001 | 1º grau (ação penal, 175 movimentações) + 2º grau: apelação (89) e embargos de declaração (16) |
| 0200200-75.2023.8.06.0001 | 1º grau, execução fiscal, com juiz e valor da ação |
| 0200300-30.2023.8.06.0001 | 1º grau (procedimento comum cível) + 2º grau (agravo de instrumento) |
| 0200100-23.2023.8.06.0001 e 0210500-96.2023.8.06.0001 | 1º grau |
| 9999998-34.2008.8.06.0001 (número válido inexistente) | 404 |
| Um processo com acesso restrito (a página só mostra a data de distribuição) | 500 |

**TJAL: não testado.** O servidor do e-SAJ do TJAL (`www2.tjal.jus.br`) não aceitou conexão nas portas 443 e 80 durante os testes (20/12/2026, 07:50 UTC), enquanto `www.tjal.jus.br` respondia. O código usa para o TJAL os mesmos caminhos do TJCE, e o próprio portal do TJAL aponta para `cpopg/open.do` e `cposg5/open.do`, mas a leitura das páginas do TJAL não foi conferida.

**Testes automáticos** (`tests/`): rodam sem rede, com páginas sintéticas que seguem a estrutura das páginas reais do TJCE, com nomes inventados. Cobrem a leitura de cada campo, o incidente do 2º grau sem `classeProcesso`, a mensagem de inexistente, outra mensagem (erro), a repetição na consulta simultânea e páginas mutiladas, que devem dar erro e não um processo com lista parcial: sem tabela, tabela vazia, primeira linha sem data, última linha sem descrição.

## Instalação

```
git clone https://github.com/Pauloh7/DesafioJus.git
cd DesafioJus
python -m venv .venv
.venv/Scripts/activate        # Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
```

Python 3.12.

## Executando

```
uvicorn api.router:app --reload
```

```
POST http://127.0.0.1:8000/search_npu/
{"npu": "0070337-91.2008.8.06.0001"}
```

## Testes

```
python -m pytest tests -v
```

## Licença

O código está sob a [licença MIT](LICENSE).

## Autor

[Paulo Henrique De Souza Gomes](https://www.linkedin.com/in/paulo-henrique-4a849139/)
