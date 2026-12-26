import inspect

from fastapi.routing import APIRoute

from dependencies import get_current_user, get_db
from main import app


def _dependency_uses_db(dependant) -> bool:
    return any(
        dep.dependency is get_db or _dependency_uses_db(dep)
        for dep in dependant.dependencies
    )


def test_db_routes_run_in_threadpool():
    async_routes = [
        route.path
        for route in app.routes
        if isinstance(route, APIRoute)
        and inspect.iscoroutinefunction(route.endpoint)
        and _dependency_uses_db(route.dependant)
    ]
    assert async_routes == []


def test_db_and_user_dependencies_are_sync():
    assert not inspect.isasyncgenfunction(get_db)
    assert not inspect.iscoroutinefunction(get_current_user)
