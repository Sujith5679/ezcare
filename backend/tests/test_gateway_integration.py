import ast
from pathlib import Path

from backend import config
from backend.tests.test_application import isolated
from backend.tests.test_product_v03 import local
from backend.tests.test_v051 import login, setup_demo


def test_inference_health_is_administrator_only(isolated, monkeypatch):
    setup_demo(isolated, monkeypatch)
    path = "/api/admin/inference/health"
    with local() as guest, local() as patient, local() as administrator:
        assert guest.get(path).status_code == 401
        login(patient, "patient")
        assert patient.get(path).status_code == 403
        login(administrator, "admin")
        health = administrator.get(path)
        assert health.status_code == 200
        assert set(health.json()) == {"groq", "ollama"}
        assert health.json()["groq"]["active"] == 0
        assert "probe" not in health.json()["groq"]


def test_application_contains_no_direct_model_transport():
    backend = Path(config.__file__).parent
    for source in backend.rglob("*.py"):
        if "tests" in source.relative_to(backend).parts:
            continue
        tree = ast.parse(source.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert not any(endpoint in node.value for endpoint in (
                    "api.groq.com", "/chat/completions", "/api/chat", "/api/generate", "/api/tags",
                )), source
            if isinstance(node, ast.Import):
                assert not any(alias.name.split(".")[0] in {"groq", "ollama", "openai"} for alias in node.names), source
            if isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] not in {"groq", "ollama", "openai"}, source
