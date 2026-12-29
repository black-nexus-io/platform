from pathlib import Path


def test_required_repository_configuration_exists() -> None:
    root = Path(__file__).resolve().parents[2]
    required_files = (
        "pyproject.toml",
        "package.json",
        "infra/dev/docker-compose.yml",
        ".env.example",
    )
    assert all((root / file_name).is_file() for file_name in required_files)
