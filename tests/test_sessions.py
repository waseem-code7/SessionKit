import asyncio
from datetime import datetime, timedelta, timezone

import fakeredis
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from sessions_kit.config import SessionConfig
from sessions_kit.core import SessionManager
from sessions_kit.middleware import SessionMiddleware
from sessions_kit.session import Session
from sessions_kit.stores.MemoryStore import MemoryStore
from sessions_kit.stores.RedisStore import RedisStore


def redis_store():
    store = RedisStore(host="localhost", port=6379, db=0, cluster_nodes=None)
    store.client = fakeredis.FakeAsyncRedis()
    return store


def make_client(**config):
    async def login(request):
        request.state.session["user"] = "bob"
        return JSONResponse({})

    async def secure_login(request):
        request.state.session.regenerate()
        request.state.session["user"] = "admin"
        return JSONResponse({})

    async def rotate(request):
        request.state.session.regenerate()
        return JSONResponse({})

    async def forget(request):
        del request.state.session["user"]
        return JSONResponse({})

    async def logout(request):
        request.state.session.destroy()
        return JSONResponse({})

    async def me(request):
        return JSONResponse(dict(request.state.session))

    app = Starlette(routes=[Route("/" + f.__name__, f) for f in (login, secure_login, rotate, forget, logout, me)])
    # Built outside an event loop, as in the README
    manager = SessionManager(SessionConfig(**config))
    app.add_middleware(SessionMiddleware, session_manager=manager)
    return TestClient(app, base_url="https://testserver"), manager.config.store


def test_login_and_logout():
    client, store = make_client(save_uninitialized=False)
    with client:
        client.get("/login")
        session_id = client.cookies["session_id"]
        assert client.get("/me").json() == {"user": "bob"}

        response = client.get("/logout")
        assert len(response.headers.get_list("set-cookie")) == 1
        assert "session_id" not in client.cookies
        assert session_id not in store._sessions
        assert client.get("/me").json() == {}


def test_anonymous_requests_store_nothing():
    client, store = make_client()
    with client:
        assert "set-cookie" not in client.get("/me").headers
        assert store._sessions == {}


def test_save_uninitialized_stores_empty_session():
    client, store = make_client(save_uninitialized=True)
    with client:
        client.get("/me")
        assert list(store._sessions) == [client.cookies["session_id"]]


def test_removing_last_key_is_saved():
    client, _ = make_client()
    with client:
        client.get("/login")
        client.get("/forget")
        assert client.get("/me").json() == {}


def test_custom_cookie_name():
    client, _ = make_client(cookie_name="sid")
    with client:
        client.get("/login")
        assert list(client.cookies) == ["sid"]
        assert client.get("/me").json() == {"user": "bob"}


@pytest.mark.parametrize("rolling", [True, False])
def test_rolling_extends_session_on_read(rolling):
    client, store = make_client(rolling=rolling, reset_interval_on_touch=500)
    with client:
        client.get("/login")
        session_id = client.cookies["session_id"]
        soon = datetime.now(timezone.utc) + timedelta(seconds=5)
        store._expiry[session_id] = soon

        response = client.get("/me")
        assert (store._expiry[session_id] > soon) is rolling
        assert ("set-cookie" in response.headers) is rolling


def test_regenerate_replaces_session_id():
    client, store = make_client()
    with client:
        client.get("/login")
        planted_id = client.cookies["session_id"]

        client.get("/secure_login")
        new_id = client.cookies["session_id"]
        assert new_id != planted_id
        assert list(store._sessions) == [new_id]
        assert client.get("/me").json() == {"user": "admin"}

        client.cookies.clear()
        response = client.get("/me", headers={"cookie": f"session_id={planted_id}"})
        assert response.json() == {}


def test_regenerate_alone_keeps_data():
    client, store = make_client(ttl_in_sec=500)
    with client:
        client.get("/login")
        old_id = client.cookies["session_id"]
        client.get("/rotate")
        assert client.cookies["session_id"] != old_id
        assert client.get("/me").json() == {"user": "bob"}
        assert client.cookies["session_id"] in store._expiry


def test_regenerate_on_first_request():
    client, store = make_client()
    with client:
        client.get("/secure_login")
        assert list(store._sessions) == [client.cookies["session_id"]]


def test_rolling_defaults_to_session_ttl():
    assert SessionConfig(ttl_in_sec=50).reset_interval_on_touch == 50
    assert SessionConfig(reset_interval_on_touch=20).reset_interval_on_touch == 20


def test_session_reads_like_a_dict():
    session = Session("id", {"a": 1}, is_new=False)
    assert list(session) == ["a"]
    assert dict(session) == {"a": 1}
    assert session.get("missing", 2) == 2


def test_memory_store_expiry():
    async def run():
        store = MemoryStore(should_delete_expired_sessions=False)
        await store.put("id", "{}", True, 60)
        store._expiry["id"] = datetime.now(timezone.utc)
        assert await store.get("id") is None
        assert not await store.exists("id")

        await store.touch("id", 60)
        assert store._expiry == {}

    asyncio.run(run())


def test_memory_store_cleanup_loop_survives_and_restarts():
    store = MemoryStore(expiration_loop_interval=0.01)

    async def run():
        await store.put("id", "{}", True, 60)
        # An expiry entry with no session used to stop the loop
        store._expiry["ghost"] = store._expiry["id"] = datetime.now(timezone.utc)
        await asyncio.sleep(0.1)
        assert store._sessions == {} and store._expiry == {}
        assert not store._cleanup_task.done()

    asyncio.run(run())
    asyncio.run(run())  # A second event loop


def test_memory_stores_are_independent():
    async def run():
        first, second = MemoryStore(), MemoryStore(expiration_loop_interval=5)
        await first.put("id", "{}", True, 60)
        assert not await second.exists("id")
        assert second.expiration_loop_interval == 5

    asyncio.run(run())


def test_custom_cleanup_task_runs():
    async def cleanup(store):
        while True:
            store.delete_expired_sessions()
            await asyncio.sleep(0.01)

    async def run():
        store = MemoryStore(async_cleanup_task=cleanup)
        await store.put("id", "{}", True, 60)
        store._expiry["id"] = datetime.now(timezone.utc)
        await asyncio.sleep(0.1)
        assert store._sessions == {}

    asyncio.run(run())


def test_redis_update_keeps_ttl():
    async def run():
        store = redis_store()
        await store.put("id", "{}", True, 100)
        await store.put("id", '{"a": 1}', False, None)
        assert await store.get("id") == b'{"a": 1}'
        assert 0 < await store.client.ttl("sessions:id") <= 100

    asyncio.run(run())


@pytest.mark.parametrize("make_store", [MemoryStore, redis_store])
def test_update_does_not_bring_back_deleted_session(make_store):
    async def run():
        store = make_store()
        await store.put("id", "{}", True, 100)
        await store.delete("id")
        await store.put("id", "{}", False, None)
        assert not await store.exists("id")

    asyncio.run(run())


def test_redis_stores_are_independent():
    async def run():
        first = RedisStore(host="a", port=6379, db=0, cluster_nodes=None)
        RedisStore(host="b", port=6379, db=0, cluster_nodes=None)
        assert first.client.connection_pool.connection_kwargs["host"] == "a"

    asyncio.run(run())
