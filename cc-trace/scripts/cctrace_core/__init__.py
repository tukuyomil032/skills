"""cctrace core: host-agnostic transcript analysis and prompt building.

Host-specific transcript parsing lives in ``cctrace_core.parsers``; everything
else in this package operates on the intermediate ``messages: list[dict]``
shape and is therefore shared across hosts.
"""
