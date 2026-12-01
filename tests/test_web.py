from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from web import Handler


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.worker = Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()

    def get(self, path):
        with urlopen(self.base + path, timeout=3) as response:
            return response.read()

    def schedule(self, draft):
        request = Request(self.base + "/api/schedule", json.dumps(draft).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=3) as response:
            return json.load(response)

    def test_sample_and_static_assets_work_with_query_strings(self):
        self.assertIn(b"Plan your day", self.get("/?demo=1"))
        self.assertIn(b"api/schedule", self.get("/app.js?v=1"))
        result = self.schedule(json.loads(self.get("/api/example")))
        self.assertEqual(result["status"], "scheduled")
        self.assertEqual([row["id"] for row in result["schedule"]],
                         ["outline", "prepare-assets", "record", "review"])

    def test_solver_reports_infeasible_and_invalid_inputs_separately(self):
        fixture = Path(__file__).resolve().parents[1] / "fixtures/conflict.json"
        self.assertEqual(self.schedule(json.loads(fixture.read_text()))["status"], "unsatisfiable")
        with self.assertRaises(HTTPError) as failure:
            self.schedule({"tasks": []})
        with failure.exception as response:
            self.assertEqual(response.code, 400)
            self.assertIn("tasks", json.load(response)["error"])
