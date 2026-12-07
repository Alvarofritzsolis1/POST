"""Reject oversized or malformed provider replies before consuming them."""
import json


def bounded_json_object(response, limit):
    if limit < 1:
        raise ValueError("Invalid provider limit")
    raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Provider response too large")
    result = json.loads(raw.decode("utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Invalid provider response")
    return result
