import json
from pathlib import Path


def test_setup_component_manifest_is_machine_readable_and_safe_by_default():
    manifest_path = Path(__file__).parents[1] / "runtime" / "setup-components.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["manifest_version"] == 1
    assert manifest["target"]["platform"] == "windows"
    assert manifest["target"]["architecture"] == "x86_64"
    assert manifest["installation_policy"]["default_network_installation"] is False
    assert manifest["installation_policy"]["default_cloud_api_calls"] is False
    assert manifest["installation_policy"]["download_large_models_without_explicit_consent"] is False

    components = {component["id"]: component for component in manifest["components"]}
    assert components["python-runtime"]["required_for_startup"] is True
    assert components["pyside6"]["required_for_startup"] is True
    assert components["ollama-service"]["delivery"] == "external_optional_integration"
    assert components["llm-model-weights"]["installer_action"] == "separate_explicit_user_consent_per_model"
    assert components["speech-model-assets"]["installer_action"] == "separate_explicit_user_consent_per_model"

    for component in manifest["components"]:
        if "archive_sha256" in component:
            digest = component["archive_sha256"]
            assert len(digest) == 64
            assert all(char in "0123456789abcdef" for char in digest)
