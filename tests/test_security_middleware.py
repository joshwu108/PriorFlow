from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from server.security_middleware import SecurityHeadersMiddleware, constant_time_compare_strings


def test_security_headers_middleware_sets_default_headers():
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware, enable_hsts=True, hsts_max_age=123)

    @app.get("/ping")
    async def ping():
        return JSONResponse({"ok": True})

    response = TestClient(app).get("/ping")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    assert response.headers["Strict-Transport-Security"] == "max-age=123; includeSubDomains"


def test_constant_time_compare_strings_requires_equal_values_and_length():
    assert constant_time_compare_strings("secret", "secret") is True
    assert constant_time_compare_strings("secret", "other") is False
    assert constant_time_compare_strings("short", "longer") is False
