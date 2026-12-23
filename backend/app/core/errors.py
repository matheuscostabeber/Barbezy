"""Formato único de erro da API: {"code": "...", "message": "..."}.

`code` é estável e em inglês (AD-015): o frontend decide o que fazer por ele.
`message` é em português e pode aparecer direto na tela.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

INTERNAL_ERROR = {"code": "INTERNAL_ERROR", "message": "Algo deu errado, tente de novo"}

# Erros HTTP que o próprio framework gera (rota inexistente, método errado...).
HTTP_ERRORS: dict[int, tuple[str, str]] = {
    401: ("UNAUTHENTICATED", "Não autenticado"),
    403: ("FORBIDDEN", "Acesso negado"),
    404: ("NOT_FOUND", "Não encontrado"),
    405: ("METHOD_NOT_ALLOWED", "Método não permitido"),
}


class ApiError(Exception):
    """Erro esperado, com código próprio. Ex.: ApiError(409, "INVALID_TRANSITION", "...")."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,  # ex.: Retry-After no 429
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers


def not_found() -> ApiError:
    return ApiError(404, *HTTP_ERRORS[404])


def unauthenticated() -> ApiError:
    return ApiError(401, *HTTP_ERRORS[401])


async def handle_api_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message},
        headers=exc.headers,
    )


async def handle_http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code, message = HTTP_ERRORS.get(exc.status_code, ("HTTP_ERROR", "Requisição inválida"))
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": code, "message": message},
        headers=exc.headers,
    )


async def handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # Só o campo e o tipo do problema: o valor enviado não volta na resposta (pode ser
    # dado pessoal) e o texto do erro do Pydantic é em inglês.
    errors = [
        {"field": ".".join(str(part) for part in error["loc"]), "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"code": "VALIDATION_ERROR", "message": "Dados inválidos", "errors": errors},
    )


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # O cliente recebe só uma mensagem genérica: stack trace e mensagem da exceção podem
    # revelar detalhes internos. O erro completo vai para o Sentry pela integração dele com
    # o FastAPI, que captura sozinha toda exceção que vira 500 (test_errors.py garante).
    return JSONResponse(status_code=500, content=INTERNAL_ERROR)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
