"""Logs em JSON no stdout, sem e-mail nem telefone (NFR-07, NFR-08).

Uma linha JSON por log: em container, o Docker guarda o stdout e qualquer ferramenta consegue
filtrar por campo ("nivel": "ERROR"). Logs identificam pessoas e registros só por ID.
"""

import json
import logging
import re
import sys
from datetime import UTC, datetime

REMOVIDO = "[removido]"

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Telefone brasileiro: +55 opcional, DDD com ou sem parênteses, 8 ou 9 dígitos com ou sem
# hífen. As bordas (?<!\d) e (?!\d) evitam apagar pedaços de números maiores.
TELEFONE = re.compile(r"(?<!\d)(?:\+?55[\s-]?)?\(?\d{2}\)?[\s-]?9?\d{4}[\s-]?\d{4}(?!\d)")


def remover_dados_pessoais(texto: str) -> str:
    return TELEFONE.sub(REMOVIDO, EMAIL.sub(REMOVIDO, texto))


def _mensagem(record: logging.LogRecord) -> str:
    # O log de acesso do uvicorn começa com o IP:porta do cliente (1º argumento), que
    # identifica uma pessoa. Trocado antes de montar a mensagem.
    if record.name == "uvicorn.access" and isinstance(record.args, tuple) and record.args:
        return str(record.msg) % (REMOVIDO, *record.args[1:])
    return record.getMessage()


class FormatoJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        dados = {
            "horario": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "nivel": record.levelname,
            "origem": record.name,
            "mensagem": remover_dados_pessoais(_mensagem(record)),
        }
        if record.exc_info:
            dados["excecao"] = remover_dados_pessoais(self.formatException(record.exc_info))
        return json.dumps(dados, ensure_ascii=False)


class _HandlerDoBarbezy(logging.StreamHandler):  # type: ignore[type-arg]
    """Marca o handler deste módulo, para configurar_logging poder ser chamada de novo."""


def configurar_logging(nivel: str = "INFO") -> None:
    handler = _HandlerDoBarbezy(sys.stdout)
    handler.setFormatter(FormatoJson())

    raiz = logging.getLogger()
    # Troca só o handler nosso; outros (ex.: o do pytest) continuam.
    raiz.handlers = [h for h in raiz.handlers if not isinstance(h, _HandlerDoBarbezy)]
    raiz.addHandler(handler)
    raiz.setLevel(nivel)

    # O uvicorn tem handlers próprios em texto puro: passam a usar o da raiz (JSON).
    for nome in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(nome)
        logger.handlers = []
        logger.propagate = True
