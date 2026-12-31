# SessionKit
A robust session management library for FastAPI that supports Redis-based storage with customizable session configuration. It features secure cookie handling, pluggable ID generation, and optional rolling sessions for flexible state management.

## Current Version
0.1

## Class Diagram
![alt text](https://i.postimg.cc/wThNbVdV/Screenshot-2025-08-11-at-2-16-46-AM.png)

## Usage
```python
from fastapi import FastAPI

from sessions_kit.core import SessionManager
from sessions_kit.config import SessionConfig
from sessions_kit.middleware import SessionMiddleware

config = SessionConfig()
sessionManager = SessionManager(config)

app = FastAPI()
app.add_middleware(SessionMiddleware, session_manager=sessionManager)
```

Initialize SessionConfig with params
```python
from sessions_kit.core import SessionManager
from sessions_kit.config import SessionConfig
from sessions_kit.id_generators.uuidGenerator import SecureRandomGenerator
from sessions_kit.serializers.JSONSerializer import JSONSerializer
from sessions_kit.stores.RedisStore import RedisStore

config = SessionConfig(
    store=RedisStore(host="localhost", port=6379, db=0, cluster_nodes=None),  # Backend store for session data
    serializer=JSONSerializer(),  # Handles serialization of session data
    id_generator=SecureRandomGenerator(),  # Generates unique session IDs
    ttl_in_sec=86400,  # Session time-to-live in seconds
    cookie_name="session_id",  # Name of the session cookie
    cookie_max_age=86400,  # Max age of the cookie in seconds
    cookie_path="/",  # Path scope of the cookie
    cookie_domain=None,  # Domain for which the cookie is valid
    cookie_secure=True,  # Cookie only sent over HTTPS
    cookie_httponly=True,  # Cookie not accessible via JavaScript
    cookie_samesite="lax",  # Controls cross-site cookie behavior
    rolling=False,  # Whether to reset expiry on every request
    reset_interval_on_touch=None,  # New TTL in seconds on every request if rolling is True (None uses ttl_in_sec)
    save_uninitialized=False  # Save new sessions that are unmodified
)
sessionManager = SessionManager(config)
```

Use session object just like a dictionary
```python
@router.post("/v1/login", status_code=status.HTTP_200_OK)
def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends(),  auth_service: AuthService = Depends(get_auth_service)):
    try:
        session: Session = request.state.session
        response = auth_service.verify_credentials(form_data.username, form_data.password)
        session.regenerate()  # New session ID, so that an ID from before login stops working
        session["user"] = response.get("user")
        return {"Status": "Success"}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail=str(e))

@router.post("/v1/logout", status_code=status.HTTP_200_OK)
def logout(request: Request):
    try:
        session: Session = request.state.session
        session.destroy()
        return {"Status": "Success"}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail=str(e))
```

Call `session.regenerate()` after the credentials are verified, and whenever a user gains more rights. The session keeps its data, gets a new ID, and the old ID is deleted at the end of the request. This protects against session fixation.

Only assigning or deleting a key marks the session as changed. If you change a nested value in place, assign it again so that it is saved:
```python
cart = session.get("cart", [])
cart.append(item)
session["cart"] = cart
```
