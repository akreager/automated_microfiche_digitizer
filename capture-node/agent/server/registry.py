"""Command registry: declare a command once and the server can dispatch it.

To add a command, put a decorated async function in any module under
agent/server/commands/. The package imports every module in it, so nothing
else needs editing:

    @command("motion.jog", params={"axis": Enum("X", "Y", "Z"), "distance": float,
                                   "feed": Opt(float)},
             requires=["relay_on", "controller_ready"], lock="motion")
    async def jog(ctx, axis, distance, feed=None):
        "Relative move of one axis."
        ...

params      name -> spec. A spec is float, int, str, bool, Enum(...), Roi,
            Json (an object, or its text as a string), ListOf(spec) or
            Opt(spec, default). Unknown or missing params
            are rejected with INVALID_PARAMS.
requires    preconditions checked before the lock is taken, in order:
            relay_on, controller_ready, not_faulted, homed, no_job (refused
            with JOB_ACTIVE while a job owns motion, the camera and the light).
lock        a resource name or tuple of names ("power", "motion", "camera").
control     False lets a client that has not claimed the session run it.
The docstring is published by system.list_commands.
"""

from dataclasses import dataclass
import inspect
import math

from .. import errors
from ..errors import CommandError


class Opt:
    def __init__(self, spec, default=None):
        self.spec = spec
        self.default = default


class Enum:
    def __init__(self, *values):
        self.values = values


class ListOf:
    def __init__(self, spec, min_items=0, max_items=None):
        self.spec = spec
        self.min_items = min_items
        self.max_items = max_items


class _Roi:
    """[x, y, w, h] in full-resolution sensor pixels."""


Roi = _Roi()


class _Json:
    """A JSON object, or its text as a string."""


Json = _Json()

PRECONDITIONS = ("relay_on", "controller_ready", "not_faulted", "homed", "no_job")
LOCKS = ("power", "motion", "camera")


@dataclass(frozen=True)
class Command:
    name: str
    function: object
    params: dict
    requires: tuple
    locks: tuple
    control: bool
    doc: str


REGISTRY = {}


def command(name, params=None, requires=(), lock=None, control=True):
    params = dict(params or {})
    requires = tuple(requires)
    locks = (lock,) if isinstance(lock, str) else tuple(lock or ())
    for item in requires:
        if item not in PRECONDITIONS:
            raise ValueError(f"{name}: unknown precondition {item!r}")
    for item in locks:
        if item not in LOCKS:
            raise ValueError(f"{name}: unknown lock {item!r}")

    def register(function):
        if not inspect.iscoroutinefunction(function):
            raise TypeError(f"{name}: command handlers must be async")
        if name in REGISTRY:
            raise ValueError(f"command {name!r} is registered twice")
        REGISTRY[name] = Command(
            name=name,
            function=function,
            params=params,
            requires=requires,
            # Always acquire in LOCKS order so two commands cannot deadlock.
            locks=tuple(sorted(locks, key=LOCKS.index)),
            control=control,
            doc=inspect.cleandoc(function.__doc__ or ""),
        )
        return function

    return register


def _invalid(message, name):
    return CommandError(errors.INVALID_PARAMS, message, param=name)


def coerce(spec, value, name):
    if spec is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise _invalid(f"{name} must be a finite number", name)
        return float(value)
    if spec is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise _invalid(f"{name} must be an integer", name)
        return value
    if spec is str:
        if not isinstance(value, str):
            raise _invalid(f"{name} must be a string", name)
        return value
    if spec is bool:
        if not isinstance(value, bool):
            raise _invalid(f"{name} must be true or false", name)
        return value
    if isinstance(spec, Enum):
        for allowed in spec.values:
            if value == allowed or (isinstance(value, str) and value.lower() == str(allowed).lower()):
                return allowed
        raise _invalid(f"{name} must be one of {', '.join(map(str, spec.values))}", name)
    if isinstance(spec, ListOf):
        if not isinstance(value, list):
            raise _invalid(f"{name} must be a list", name)
        if len(value) < spec.min_items or (spec.max_items is not None and len(value) > spec.max_items):
            raise _invalid(f"{name} has the wrong number of items", name)
        return [coerce(spec.spec, item, f"{name}[{index}]") for index, item in enumerate(value)]
    if spec is Json:
        if not isinstance(value, (dict, str)):
            raise _invalid(f"{name} must be a JSON object or its text", name)
        return value
    if spec is Roi:
        if (not isinstance(value, list) or len(value) != 4
                or not all(isinstance(v, int) and not isinstance(v, bool) for v in value)):
            raise _invalid(f"{name} must be [x, y, w, h] in integer sensor pixels", name)
        return value
    raise TypeError(f"unsupported parameter spec for {name}: {spec!r}")


def validate(cmd, params):
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise CommandError(errors.INVALID_PARAMS, "params must be a JSON object")
    unknown = sorted(set(params) - set(cmd.params))
    if unknown:
        raise CommandError(errors.INVALID_PARAMS, f"unknown params: {', '.join(unknown)}",
                           accepted=sorted(cmd.params))
    values = {}
    for name, spec in cmd.params.items():
        optional = isinstance(spec, Opt)
        if params.get(name) is None:
            if not optional:
                raise _invalid(f"{name} is required", name)
            values[name] = spec.default
            continue
        values[name] = coerce(spec.spec if optional else spec, params[name], name)
    return values


def describe_spec(spec):
    if isinstance(spec, Opt):
        described = describe_spec(spec.spec)
        described["optional"] = True
        if spec.default is not None:
            described["default"] = spec.default
        return described
    if spec in (float, int, str, bool):
        return {"type": spec.__name__}
    if isinstance(spec, Enum):
        return {"type": "enum", "values": list(spec.values)}
    if isinstance(spec, ListOf):
        return {"type": "list", "items": describe_spec(spec.spec)}
    if spec is Roi:
        return {"type": "roi", "doc": "[x, y, w, h] sensor pixels"}
    if spec is Json:
        return {"type": "json", "doc": "a JSON object, or its text as a string"}
    return {"type": repr(spec)}


def describe(cmd):
    return {
        "name": cmd.name,
        "params": {name: describe_spec(spec) for name, spec in cmd.params.items()},
        "requires": list(cmd.requires),
        "locks": list(cmd.locks),
        "control": cmd.control,
        "doc": cmd.doc,
    }
