"""Thin wrapper over requests so adapters can be tested without network access."""

import requests


def post(url: str, **kwargs) -> dict:
    resp = requests.post(url, timeout=15, **kwargs)
    resp.raise_for_status()
    return resp.json()
