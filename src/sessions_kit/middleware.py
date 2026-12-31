from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from sessions_kit.core import SessionManager


class SessionMiddleware(BaseHTTPMiddleware):

    def __init__(self, app, session_manager: SessionManager):
        super().__init__(app)
        self.session_manager = session_manager


    def set_cookie_in_response(self, session_id: str, response: Response):
        cookie_conf = self.session_manager.get_cookie_config(session_id, "CREATE")
        response.set_cookie(**cookie_conf)

    def remove_cookie_from_response(self, session_id: str, response: Response):
        cookie_conf = self.session_manager.get_cookie_config(session_id, "DELETE")
        response.delete_cookie(**cookie_conf)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:

        session_id = request.cookies.get(self.session_manager.config.cookie_name)
        session = await self.session_manager.load_session(session_id)
        request.state.session = session

        response: Response = await call_next(request)

        # Destroyed sessions are only removed, never written back
        if await self.session_manager.remove_inactive_session(session):
            self.remove_cookie_from_response(session.session_id, response)
            return response

        rolling = self.session_manager.config.rolling

        # The ID of a new session was never sent to a client, so it can be kept
        if session.needs_new_id and not session.is_new:
            await self.session_manager.regenerate_session(session)
        elif session.is_new or session.modified:
            await self.session_manager.update_session(session)
        elif rolling:
            await self.session_manager.touch_session(session.session_id)

        # Rolling sessions resend the cookie so that its max-age is extended too
        if (session.is_new and self.session_manager.should_store_cookie(session)) or (rolling and not session.is_new):
            self.set_cookie_in_response(session.session_id, response)

        return response
