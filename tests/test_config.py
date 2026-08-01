from codemate.config import load_config


def test_defaults_include_mcp_servers():
    config = load_config()
    assert config["mcp_servers"] == {}


def test_load_config_merges_mcp_servers(tmp_path, monkeypatch):
    (tmp_path / ".codemate").mkdir()
    (tmp_path / ".codemate" / "config.yaml").write_text(
        "mcp_servers:\n"
        "  fs:\n"
        "    command: [\"npx\", \"server.js\"]\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    config = load_config()
    assert config["mcp_servers"]["fs"]["command"] == ["npx", "server.js"]


def test_cli_args_override_config(tmp_path, monkeypatch):
    (tmp_path / ".codemate").mkdir()
    (tmp_path / ".codemate" / "config.yaml").write_text(
        "model: local-model\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    config = load_config({"model": "cli-model"})
    assert config["model"] == "cli-model"
