import json
import unittest
from unittest.mock import patch

from ollama_worker import _request, run_role


class OllamaWorkerTests(unittest.TestCase):
    @patch("ollama_worker._request")
    def test_sends_one_stateless_role_request_to_installed_model(self, request):
        request.side_effect = [
            {"models": [{"name": "synthetic:latest"}]},
            {"done": True, "message": {"content": '{"shortlist": []}'}},
        ]
        result = run_role({"race_id": "synthetic"}, role="primary", model="synthetic:latest")
        self.assertEqual(result, {"shortlist": []})
        check, generate = request.call_args_list
        connection = check.args[0]
        self.assertEqual((connection.host, connection.port), ("127.0.0.1", 11434))
        self.assertEqual(check.args[1:], ("GET", "/api/tags"))
        self.assertEqual(generate.args[1:3], ("POST", "/api/chat"))
        body = json.loads(generate.args[3])
        self.assertEqual(body["model"], "synthetic:latest")
        self.assertFalse(body["stream"])
        self.assertEqual(body["format"]["required"], ["runners", "shortlist", "important_passes"])
        self.assertIn("material_gaps", body["format"]["properties"]["runners"]["items"]["required"])
        self.assertEqual(body["options"]["temperature"], 0)
        self.assertEqual(json.loads(body["messages"][1]["content"]), {"race_id": "synthetic"})

    @patch("ollama_worker._request")
    def test_missing_or_remote_model_does_not_generate(self, request):
        for models in ([], [{"name": "synthetic:latest", "remote_host": "remote"}]):
            with self.subTest(models=models):
                request.reset_mock()
                request.return_value = {"models": models}
                with self.assertRaisesRegex(ValueError, "installed locally"):
                    run_role({}, role="primary", model="synthetic:latest")
                request.assert_called_once()

    @patch("ollama_worker._request")
    def test_truncated_or_non_object_response_fails(self, request):
        for output in (
            {"done": True, "done_reason": "length", "message": {"content": "{}"}},
            {"done": False, "message": {"content": "{}"}},
            {"done": True, "message": {"content": "[]"}},
        ):
            with self.subTest(output=output):
                request.side_effect = [{"models": [{"name": "synthetic:latest"}]}, output]
                with self.assertRaises(ValueError):
                    run_role({}, role="independent", model="synthetic:latest")

    def test_loopback_http_redirect_is_not_followed(self):
        with patch("http.client.HTTPConnection") as connection:
            response = connection.return_value.getresponse.return_value.__enter__.return_value
            response.status = 302
            with self.assertRaisesRegex(ValueError, "HTTP 302"):
                _request(connection.return_value, "GET", "/api/tags")
            connection.return_value.request.assert_called_once()
