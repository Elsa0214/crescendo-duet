"""Loads config.yaml and the secrets in .env, so every file reads the same settings."""

import os

import yaml
from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# .env holds secrets (API key, webhook URL). It is never committed to Git.
load_dotenv(os.path.join(ROOT, ".env"))


def path(*parts):
    """Turn a path relative to the project folder into a full path."""
    return os.path.join(ROOT, *parts)


def load():
    with open(path("config.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


CFG = load()
