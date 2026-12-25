"""Config API - Application configuration management"""

from typing import Any

from src.utils.app_config import ark_settings_update, load_app_config, public_app_config, save_app_config


class ConfigAPI:
    """API for application configuration"""

    def get_config(self) -> dict[str, Any]:
        """Get application configuration"""
        return public_app_config(load_app_config())

    def save_config(self, config: dict[str, Any]) -> bool:
        """Save application configuration"""
        if isinstance(config.get("seedance"), dict):
            settings = dict(config["seedance"])
            # Public snapshots can be stale after a provider switch in AI settings.
            if "api_key" not in settings:
                settings.pop("api_key_provider", None)
            config = {**config, "seedance": ark_settings_update(settings)}
        # Immediate settings have dedicated APIs; stale drafts must never
        # overwrite them or persist the runtime-only availability flag.
        save_app_config(
            {
                key: value
                for key, value in config.items()
                if key
                not in {"ark_audit_enabled", "ark_audit_available", "cli_generation_enabled", "ignored_update_version"}
            }
        )
        return True
