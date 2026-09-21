import pytest

from app.core.config import ConfigurationError, load_settings


def test_invalid_value_fails_naming_the_variable_but_not_the_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOCS_ENABLED", "s3cret-typo")

    with pytest.raises(ConfigurationError) as excinfo:
        load_settings()

    assert "DOCS_ENABLED" in str(excinfo.value)
    assert "s3cret-typo" not in str(excinfo.value)
