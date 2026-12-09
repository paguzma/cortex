import tomllib

from cortex import clients


def test_codex_config_toml_parses():
    data = tomllib.loads(clients.codex_config_toml("https://cortex.example/"))
    server = data["mcp_servers"]["cortex"]
    assert server == {"url": "https://cortex.example/mcp",
                      "bearer_token_env_var": "CORTEX_MCP_TOKEN",
                      "default_tools_approval_mode": "auto"}
    assert data["plugins"] == {"cortex@cortex": {"enabled": True},
                               "my-skills@cortex": {"enabled": True}}


def test_codex_client_has_no_token_in_toml():
    out = clients.codex_client("https://cortex.example", "mcp-secret", "plug-secret")
    assert "mcp-secret" not in out["config_toml"] and "plug-secret" not in out["config_toml"]
    assert out["env"] == {"CORTEX_MCP_TOKEN": "mcp-secret"}
    assert out["marketplace_url"] == "https://cortex:plug-secret@cortex.example/plugins.git"
    assert out["marketplace_command"] == f"codex plugin marketplace add {out['marketplace_url']}"
    assert "launchctl setenv CORTEX_MCP_TOKEN" in out["env_instructions"]["macos"]
    assert "mcp-secret" in out["env_instructions"]["windows"]


def test_agents_md_block():
    md = clients.AGENTS_MD
    assert md.startswith("<!-- cortex:start -->") and md.rstrip().endswith("<!-- cortex:end -->")
    for skill in ("mem-search", "mem-save", "mem-close"):
        assert skill in md
    assert "no responde" in md


def test_agents_md_skills_exist():
    from cortex.seed import assets
    skills = {p.name for p in (assets() / "plugin" / "skills").iterdir()}
    for skill in ("mem-search", "mem-save", "mem-close"):
        assert skill in skills
