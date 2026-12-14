NOME = "cotacao_dolar"
DESCRICAO = "Informa a cotação atual do dólar em reais"
PARAMETROS = {}
TESTE = {}


def falar_valor(valor):
    reais, centavos = divmod(round(valor * 100), 100)
    nome_reais = "real" if reais == 1 else "reais"
    nome_centavos = "centavo" if centavos == 1 else "centavos"
    return f"{reais} {nome_reais} e {centavos} {nome_centavos}"


def executar(args):
    try:
        resposta = httpx.get("https://economia.awesomeapi.com.br/json/last/USD-BRL", timeout=10)
        resposta.raise_for_status()
        valor = float(resposta.json()["USDBRL"]["bid"])
        return f"O dólar está em {falar_valor(valor)}."
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        pass

    try:
        resposta = httpx.get("https://open.er-api.com/v6/latest/USD", timeout=10)
        resposta.raise_for_status()
        valor = float(resposta.json()["rates"]["BRL"])
        return f"Pela última atualização diária, o dólar está em {falar_valor(valor)}."
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return "Não consegui consultar a cotação do dólar agora. Tente de novo daqui a pouco."


import httpx
