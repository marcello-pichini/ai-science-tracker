CREATE TABLE mcp_tool_daily (
  day TEXT NOT NULL,
  client_family TEXT NOT NULL CHECK (client_family IN ('claude', 'codex', 'openai', 'pi_desktop', 'other')),
  tool TEXT NOT NULL,
  succeeded INTEGER NOT NULL DEFAULT 0,
  failed INTEGER NOT NULL DEFAULT 0,
  unclassified INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, client_family, tool)
) STRICT, WITHOUT ROWID;
