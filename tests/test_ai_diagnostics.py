from types import SimpleNamespace

from openai import AuthenticationError
import pytest

from finsight.ai_diagnostics import configuration_summary
from finsight.ai_engine import analyze_financial_data
from finsight.demo_dataset import load_demo_state
from finsight.grounded_chat import interpret_evidence


@pytest.mark.parametrize(("provider_code", "expected"), [
    ("invalid_api_key", "HTTP 401, invalid_api_key"),
    ("ip_not_authorized", "HTTP 401, ip_not_authorized"),
    ("sensitive-provider-value", "HTTP 401, unclassified reason"),
    (None, "HTTP 401, unclassified reason"),
])
def test_401_keeps_calculated_answers_and_redacts_provider_details(monkeypatch, provider_code, expected):
    monkeypatch.setenv("FINSIGHT_LIVE_AI", "1")
    response = SimpleNamespace(status_code=401, request=object(), headers={})
    error = AuthenticationError("sensitive-provider-message", response=response, body={"code": provider_code})

    def create(**request):
        raise error

    monkeypatch.setattr("finsight.ai_engine.get_client", lambda: SimpleNamespace(responses=SimpleNamespace(create=create)))
    interpretation = interpret_evidence("Explain the change", {"E0": "Synthetic evidence"}, enabled=True)
    report = analyze_financial_data("Prepare an executive financial performance report", load_demo_state()["validated_data"])
    check = report["numerical_verification"]
    assert not interpretation.text and not check["generated_synthesis"]
    assert report["verification"]["passed"] and check["rendered_fields"] > 0
    for diagnostic in (interpretation.status, check["commentary_diagnostic"]):
        assert expected in diagnostic
        assert "sensitive-provider" not in diagnostic


def test_configuration_summary_reports_precedence_without_values():
    env = {"OPENAI_API_KEY": "process-value", "OPENAI_BASE_URL": "https://user:private@example.test/v1"}
    dotenv = {"OPENAI_API_KEY": "file-value", "OPENAI_PROJECT_ID": "private-project"}
    assert configuration_summary(env, dotenv) == {
        "API key source": "process environment (differs from .env)",
        "API endpoint": "custom or invalid override",
        "Organization override source": "unset",
        "Project override source": ".env",
    }
    assert configuration_summary({"OPENAI_API_KEY": ""}, dotenv)["API key source"] == "process environment (empty)"
    assert configuration_summary({}, dotenv)["API endpoint"] == "standard OpenAI"
