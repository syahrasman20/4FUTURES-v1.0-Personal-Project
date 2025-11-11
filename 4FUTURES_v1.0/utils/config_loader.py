# utils/config_loader.py
import yaml
from dotenv import load_dotenv
import os
from pathlib import Path

def load_config():
    """
    Loads configuration from settings.yaml and securely from environment variables.
    
    It reads the base configuration from 'config/settings.yaml', then overrides
    any matching keys with values found in a '.env' file or system environment variables.
    """
    # Explicitly load the .env file from the project root
    dotenv_path = Path(__file__).parent.parent / '.env'
    load_dotenv(dotenv_path=dotenv_path, override=True)

    config_path = Path(__file__).parent.parent / 'config' / 'settings.yaml'

    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
    except FileNotFoundError:
        # Fallback to an empty config if file is missing, allows env-only operation
        config = {}
        print(f"Warning: Configuration file not found at {config_path}. Relying on environment variables.")
    except yaml.YAMLError as e:
        print(f"Error parsing YAML file: {e}")
        return {}

    # Override with environment variables for security and flexibility
    for key in config.keys():
        env_value = os.getenv(key)
        if env_value:
            # Attempt to cast to the same type as the value in YAML
            original_type = type(config[key])
            try:
                if original_type == bool:
                    config[key] = env_value.lower() in ('true', '1', 't')
                else:
                    config[key] = original_type(env_value)
            except (ValueError, TypeError):
                config[key] = env_value

    # Load keys that might only exist in the environment (like API keys)
    env_only_keys = [
        'OKX_API_KEY', 'OKX_SECRET_KEY', 'OKX_PASSPHRASE',
        'TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID'
    ]
    for key in env_only_keys:
        env_value = os.getenv(key)
        if env_value:
            config[key] = env_value

    return config

config = load_config()
