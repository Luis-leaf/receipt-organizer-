import re
from collections import Counter
from datetime import datetime

from organizer.models import Extrato, Transacao, valor_br

DATA = r"\d{2}/\d{2}/\d{4}"
VALOR = r"-?[\d.]+,\d{2}"

LINHA = re.compile(rf"^({DATA}) (.+?) ({VALOR})$")
# Layout novo (dez/2026): o saldo do dia vem só com data e valor, sem descrição
SALDO = re.compile(rf"^{DATA} {VALOR}$")
CABECALHO = re.compile(r"^data lançamentos", re.IGNORECASE)
FIM_LANCAMENTOS = re.compile(r"^(posição consolidada|aviso)", re.IGNORECASE)

PERIODO = re.compile(rf"período de visualização: ({DATA}) até ({DATA})", re.IGNORECASE)
CONTA = re.compile(r"agência: (\d+) conta: (\d+)-(\w)", re.IGNORECASE)


def eh_itau(linhas: list[str]) -> bool:
    texto = "\n".join(linhas).lower()
    cabecalho = "extrato conta / lançamentos" in texto or "extrato conta corrente" in texto
    return cabecalho and "itau" in texto


def _data(valor: str):
    return datetime.strptime(valor, "%d/%m/%Y").date()


def _conta(texto: str) -> str:
    match = CONTA.search(texto)
    if not match:
        return ""
    agencia, numero, digito = match.groups()
    # O layout antigo mostra a conta com zero à esquerda (050908-4) e o novo não (50908-4);
    # padroniza para os dois caírem na mesma conta.
    return f"{agencia}/{int(numero):06d}-{digito}"


def _lancamentos(linhas: list[str]) -> list[tuple[str, str, str]]:
    """(data, descrição, valor) de cada lançamento, juntando descrições quebradas em várias linhas."""
    lancamentos: list[list[str]] = []
    dentro = False
    aberto = False  # o último lançamento ainda pode receber continuação de descrição

    for linha in linhas:
        if CABECALHO.match(linha):
            dentro = True
            aberto = False
            continue
        if not dentro:
            continue
        if FIM_LANCAMENTOS.match(linha):
            dentro = False
            aberto = False
            continue

        if SALDO.match(linha):
            aberto = False
            continue

        match = LINHA.match(linha)
        if match:
            data, descricao, valor = match.groups()
            if descricao.startswith("SALDO DO DIA"):
                aberto = False
                continue
            lancamentos.append([data, descricao, valor])
            aberto = True
        elif aberto:
            lancamentos[-1][1] += f" {linha}"

    return [(data, descricao, valor) for data, descricao, valor in lancamentos]


def parse_itau(linhas: list[str]) -> Extrato:
    texto = "\n".join(linhas)

    periodo = PERIODO.search(texto)
    if not periodo:
        raise ValueError("Extrato Itaú sem período de visualização")

    conta = _conta(texto)

    transacoes = []
    # O PDF não tem id de operação. Para reimportações não duplicarem (e lançamentos
    # idênticos no mesmo dia não se perderem) o id é a ocorrência dentro do arquivo.
    ocorrencias: Counter[str] = Counter()

    for data, descricao, valor in _lancamentos(linhas):
        base = f"{data}|{descricao}|{valor}"
        ocorrencias[base] += 1

        transacoes.append(
            Transacao(
                banco="itau",
                conta=conta,
                data=_data(data),
                valor=valor_br(valor),
                descricao=descricao,
                id_externo=f"{base}|{ocorrencias[base]}",
            )
        )

    return Extrato(
        banco="itau",
        conta=conta,
        inicio=_data(periodo.group(1)),
        fim=_data(periodo.group(2)),
        transacoes=transacoes,
        # Sem id estável (e com descrições que mudam entre layouts), o extrato mais
        # recente substitui o que já havia no mesmo período em vez de somar a ele.
        substitui_periodo=True,
    )
