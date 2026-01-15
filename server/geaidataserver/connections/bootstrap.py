"""Bootstrap connections loader.

Loads system connections from configuration file (YAML/JSON).
These connections are NOT stored in the database to avoid bootstrap cycle.

The bootstrap connection ("system") is used for:
- CDM pack metadata storage
- Ontology metadata storage
- User connection configuration storage
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from geaidataserver.connections.models import Connection, ConnectionStatus

logger = logging.getLogger(__name__)

# Default config path relative to server/
DEFAULT_CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "connections.yaml"


def load_bootstrap_connections(config_path: Path | str | None = None) -> list[Connection]:
    """Load bootstrap connections from YAML/JSON config file.

    Bootstrap connections are loaded from config (not database) to avoid
    circular dependency at startup.

    Args:
        config_path: Path to config file. If None, uses default location.

    Returns:
        List of Connection objects from config.

    Example config (connections.yaml):
        bootstrap:
          system:
            id: "system"
            project_id: "__system__"
            connector_type: "duckdb"
            config:
              path: "${GEAI_SYSTEM_DB_PATH::memory:}"
    """
    if config_path is None:
        config_path = DEFAULT_CONFIG_PATH
    elif isinstance(config_path, str):
        config_path = Path(config_path)

    if not config_path.exists():
        logger.info(f"Config file not found at {config_path}, using defaults")
        return [_create_default_system_connection()]

    try:
        data = _load_config_file(config_path)
    except Exception as e:
        logger.warning(f"Error loading config from {config_path}: {e}, using defaults")
        return [_create_default_system_connection()]

    bootstrap_config = data.get("bootstrap", {})
    if not bootstrap_config:
        logger.info("No bootstrap connections in config, using defaults")
        return [_create_default_system_connection()]

    connections = []
    for name, conn_data in bootstrap_config.items():
        try:
            conn = _parse_connection(name, conn_data)
            connections.append(conn)
            logger.info(f"Loaded bootstrap connection: {name} ({conn.connector_type})")
        except Exception as e:
            logger.error(f"Error parsing bootstrap connection '{name}': {e}")

    if not connections:
        logger.warning("No valid bootstrap connections loaded, using defaults")
        return [_create_default_system_connection()]

    return connections


def get_system_connection(config_path: Path | str | None = None) -> Connection:
    """Get the system bootstrap connection.

    This is a convenience function to get the "system" connection
    which is used for internal metadata storage.

    Args:
        config_path: Path to config file.

    Returns:
        The system Connection.

    Raises:
        ValueError: If no system connection is configured.
    """
    connections = load_bootstrap_connections(config_path)

    for conn in connections:
        if conn.id == "system" or conn.name == "system":
            return conn

    # If no explicit "system" connection, use the first one
    if connections:
        logger.warning("No 'system' connection found, using first bootstrap connection")
        return connections[0]

    raise ValueError("No bootstrap connections available")


def _create_default_system_connection() -> Connection:
    """Create default in-memory system connection for development."""
    path = os.getenv("GEAI_SYSTEM_DB_PATH", ":memory:")

    return Connection(
        id="system",
        project_id="__system__",
        connector_type="duckdb",
        name="system",
        config={"path": path},
        status=ConnectionStatus.ACTIVE,
        metadata={"description": "Default system connection", "managed": True},
    )


def _load_config_file(path: Path) -> dict[str, Any]:
    """Load config from YAML or JSON file."""
    content = path.read_text()

    if path.suffix in (".yaml", ".yml"):
        try:
            import yaml
            return yaml.safe_load(content) or {}
        except ImportError:
            logger.warning("PyYAML not installed, trying JSON parse")

    # Try JSON
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        # Try YAML-style parsing for simple cases
        return _simple_yaml_parse(content)


def _simple_yaml_parse(content: str) -> dict[str, Any]:
    """Simple YAML-like parser for basic nested dicts (fallback if PyYAML not available)."""
    try:
        import yaml
        return yaml.safe_load(content) or {}
    except ImportError:
        raise ImportError(
            "PyYAML is required to parse YAML config files. "
            "Install it with: pip install pyyaml"
        )


def _parse_connection(name: str, data: dict[str, Any]) -> Connection:
    """Parse connection data from config dict."""
    # Expand environment variables in config
    config = _expand_env_vars(data.get("config", {}))

    return Connection(
        id=data.get("id", name),
        project_id=data.get("project_id", "__system__"),
        connector_type=data["connector_type"],
        name=data.get("name", name),
        config=config,
        auth_ref=data.get("auth_ref"),
        network_profile=data.get("network_profile", "default"),
        enabled_capabilities=data.get("enabled_capabilities", []),
        status=ConnectionStatus.ACTIVE,
        metadata=data.get("metadata", {}),
    )


def _expand_env_vars(config: dict[str, Any]) -> dict[str, Any]:
    """Expand ${VAR:default} patterns in config values.

    Syntax:
        ${VAR} - Use environment variable VAR
        ${VAR:default} - Use VAR or default if not set

    Args:
        config: Config dict with potential env var references.

    Returns:
        Config dict with expanded values.
    """
    result = {}

    for key, value in config.items():
        if isinstance(value, str):
            result[key] = _expand_env_string(value)
        elif isinstance(value, dict):
            result[key] = _expand_env_vars(value)
        elif isinstance(value, list):
            result[key] = [
                _expand_env_string(v) if isinstance(v, str) else v
                for v in value
            ]
        else:
            result[key] = value

    return result


def _expand_env_string(value: str) -> str:
    """Expand environment variables in a string value."""
    # Pattern: ${VAR} or ${VAR:default}
    pattern = r'\$\{([^}:]+)(?::([^}]*))?\}'

    def replacer(match: re.Match) -> str:
        var_name = match.group(1)
        default = match.group(2) if match.group(2) is not None else ""
        return os.getenv(var_name, default)

    return re.sub(pattern, replacer, value)
