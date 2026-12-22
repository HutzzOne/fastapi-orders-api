import inspect

from fastapi.routing import APIRoute

from dependencies import get_current_user, get_db
from main import app


def _dependencia_usa_banco(dependant) -> bool:
    return any(
        dep.dependency is get_db or _dependencia_usa_banco(dep)
        for dep in dependant.dependencies
    )


def test_rotas_com_banco_rodam_em_threadpool():
    rotas_assincronas = [
        route.path
        for route in app.routes
        if isinstance(route, APIRoute)
        and inspect.iscoroutinefunction(route.endpoint)
        and _dependencia_usa_banco(route.dependant)
    ]
    assert rotas_assincronas == []


def test_dependencias_de_banco_e_usuario_sao_sincronas():
    assert not inspect.isasyncgenfunction(get_db)
    assert not inspect.iscoroutinefunction(get_current_user)
