import unittest

import httpx
from app.main import app


class FoundationTests(unittest.IsolatedAsyncioTestCase):
    async def test_health(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/health")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"status": "ok", "service": "documind", "phase": 5})

    def test_public_surface_only_health(self):
        self.assertEqual(set(app.openapi()["paths"]), {"/health"})

    async def test_unimplemented_route_is_not_mocked(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            self.assertEqual((await client.get("/v1/documents")).status_code, 404)
