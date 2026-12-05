"""Command modules. Every module in this package is imported at startup, which
registers its @command functions. Add a command by adding a module here."""

import importlib
import pkgutil


def load_all():
    for module in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{module.name}")
