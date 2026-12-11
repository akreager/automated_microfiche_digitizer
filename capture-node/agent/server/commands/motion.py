"""Motion commands. Units are mm and mm/min in machine coordinates.

Moves wait for completion by default: the controller's completion barrier,
then a fresh position report that must match the target. With wait=false a
move returns once the controller accepts it; use motion.wait_idle before
relying on the position.
"""

from ... import clock
from ..registry import Enum, ListOf, Opt, command


AXIS = Enum("X", "Y", "Z")
MOVING = ["relay_on", "controller_ready", "not_faulted", "no_job"]


def _result(ctx, position, completed_ns):
    result = {"position": position, "homed": sorted(ctx.motion.homed), "complete": completed_ns is not None}
    if completed_ns is not None:
        result["t_complete"] = clock.wall_from_ns(completed_ns)
    return result


@command("motion.home", params={"axes": Opt(ListOf(AXIS, 1, 3)), "after_home": Opt(bool, True)},
         requires=["relay_on", "controller_ready", "no_job"], lock="motion")
async def home(ctx, axes=None, after_home=True):
    """Home the given axes (default all) and confirm the reported position.

    After a full home, the node then moves to positions.after_home when the
    config sets it, unless after_home is false. A partial home never moves on.
    This is also the explicit recovery from a latched fault.
    """
    axes = tuple(axis.lower() for axis in (axes or ("X", "Y", "Z")))
    target = ctx.motion.after_home_target(axes) if after_home else None
    position, completed = await ctx.motion.home(axes, travel=after_home)
    result = _result(ctx, position, completed)
    result["after_home"] = [target[axis] for axis in ("x", "y", "z")] if target else None
    return result


@command("motion.jog", params={"axis": AXIS, "distance": float, "feed": Opt(float), "wait": Opt(bool, True)},
         requires=MOVING, lock="motion")
async def jog(ctx, axis, distance, feed=None, wait=True):
    """Relative move of one homed axis, checked against the soft limits."""
    position, completed = await ctx.motion.jog(axis.lower(), distance, feed, wait)
    return _result(ctx, position, completed)


@command("motion.move", params={"x": Opt(float), "y": Opt(float), "z": Opt(float), "feed": Opt(float),
                                "wait": Opt(bool, True)},
         requires=MOVING, lock="motion")
async def move(ctx, x=None, y=None, z=None, feed=None, wait=True):
    """Absolute move of one or more homed axes, checked against the soft limits."""
    position, completed = await ctx.motion.move({"x": x, "y": y, "z": z}, feed, wait)
    return _result(ctx, position, completed)


@command("motion.wait_idle", params={"timeout_s": Opt(float)}, requires=MOVING, lock="motion")
async def wait_idle(ctx, timeout_s=None):
    """Wait for motion to finish, then confirm a fresh idle position."""
    async with ctx.motion.operation() as epoch:
        position, completed = await ctx.motion.wait_idle(timeout_s, epoch=epoch)
    return _result(ctx, position, completed)


@command("motion.position", requires=["relay_on", "controller_ready", "no_job"], lock="motion")
async def position(ctx):
    """Current position. Confirmed after a completion barrier once any axis is
    homed; before homing it is the controller's unverified report."""
    if not ctx.motion.homed or ctx.motion.fault:
        status = await ctx.motion.raw_status()
        return {"position": status["position"], "state": status["state"], "confirmed": False,
                "homed": sorted(ctx.motion.homed), "fault": ctx.motion.fault}
    result = {"position": await ctx.motion.position(), "confirmed": True, "homed": sorted(ctx.motion.homed)}
    result["t_complete"] = clock.wall_from_ns(ctx.motion.last_completion_ns)
    return result


@command("motion.stop", control=False)
async def stop(ctx):
    """Stop motion immediately. Bypasses the queue and every lock.

    Any connected client may stop the machine, not only the controller. On
    Marlin (M410) the stop is abrupt, so homed state is cleared.
    """
    result = await ctx.motion.stop("motion.stop from " + str(ctx.connection.peer))
    result["homed"] = sorted(ctx.motion.homed)
    return result
