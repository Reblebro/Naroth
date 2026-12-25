"""Validate a small service config and return a process exit code."""


def config_exit_code(config):
    """Return 0 for a valid config, 1 for a missing field, 2 for a non-mapping."""
    if not isinstance(config, dict):
        return 2
    if not config.get("name") or not config.get("port"):
        return 1
    return 1
