from pathlib import Path

from kings.config import Settings


def test_blockmetric_key_file_loads_env_style_secret(tmp_path: Path):
    path = tmp_path / "blockmetric.env"
    path.write_text("SHARK_BLOCKMETRIC_API_KEY=read-only-test-key\n", encoding="utf-8")

    settings = Settings(
        _env_file=None,
        blockmetric_enabled=True,
        blockmetric_api_key_file=str(path),
    )

    assert settings.blockmetric_api_key == "read-only-test-key"


def test_missing_blockmetric_key_file_fails_closed():
    settings = Settings(
        _env_file=None,
        blockmetric_enabled=True,
        blockmetric_api_key_file="missing-blockmetric.env",
    )

    assert settings.blockmetric_api_key == ""
