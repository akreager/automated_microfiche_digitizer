"""Firmware dialects, selected by controller.dialect in the node config."""

from .base import Dialect, Kind, Status
from .grblhal import GrblHalDialect
from .marlin import MarlinDialect


DIALECTS = {"marlin": MarlinDialect, "grblhal": GrblHalDialect}


def create(name):
    return DIALECTS[name]()


__all__ = ["Dialect", "Kind", "Status", "create", "DIALECTS"]
