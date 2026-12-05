# Integrations MCP Plugin Template

This plugin ships **disabled by default** (`"disabled": true` in `plugin.json`) so cloning `super-proyecto` never fails or exposes unused tools before credentials are configured.

## Enabling Specific MCP Servers

1. Remove servers you do not need from `mcp_config.json` (least-privilege allowlist).
2. Provide required environment variables locally without committing secrets.
3. Enable the plugin by setting `"disabled": false` in `plugin.json` or running `agy plugin enable integrations-template`.
4. Run `security-audit` criteria before committing MCP changes.
