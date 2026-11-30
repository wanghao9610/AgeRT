"""Application interfaces and programmatic SDK packages for AgeRT.

Contains shared session-following logic (``base`` and ``schema``) together with
the interactive terminal (``cli``), browser UI (``web``), MCP stdio server
(``mcp``), and Python programmatic (``sdk``) frontends. This package performs
no eager re-exports so importing one frontend does not pull in optional UI or
server dependencies required only by the others.
"""
