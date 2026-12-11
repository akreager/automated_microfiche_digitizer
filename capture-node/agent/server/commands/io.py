"""Controller outputs. Names and lines come from controller.outputs in the
node config, so a new board needs a config change, not a code change.

With a supervisor section in the config (DN-MFDIG-16 9.1), the supervisor
owns the light (backlight) and the blower (led_fan): requests for them go to
it. The light comes on only with a fresh TH0 reading and the blower set
first; a blower request may raise the blower, never lower it below the
supervisor's level.
"""

from ...nodeconfig import BLOWER_OUTPUT, LIGHT_OUTPUT
from ..registry import Enum, Opt, command


def _is_off(state, level):
    return (state == "off" and level is None) or (level == 0 and state is None)


async def _light(ctx, state, level, source):
    if _is_off(state, level):
        return await ctx.node.light_off(state=state, level=level, reason=source)
    async with ctx.node.locks["motion"]:
        if ctx.node.supervisor is not None:
            return await ctx.node.supervisor.light_on(state=state, level=level)
        return await ctx.motion.set_output(LIGHT_OUTPUT, state=state, level=level)


@command("io.backlight", params={"state": Opt(Enum("on", "off")), "level": Opt(int)},
         requires=["relay_on", "controller_ready", "no_job"])
async def backlight(ctx, state=None, level=None):
    """Switch the backlight on or off, or set a level from 0 (off) to 255.
    Give exactly one. 'on' sends controller.outputs.backlight.on_level.

    On and levels above 0 take the motion lock. With the supervisor they need
    a fresh TH0 reading (else THERMAL_SENSOR), and the blower is set first.
    Off (state=off or level=0) does not wait for the motion lock: it must be
    acknowledged within controller.light_off_timeout_s, or the node drops
    the relay, which cuts the light's power, and replies LIGHT_OFF_TIMEOUT.
    """
    return await _light(ctx, state, level, "io.backlight")


@command("io.output", params={"name": str, "state": Opt(str), "level": Opt(int)},
         requires=["relay_on", "controller_ready", "no_job"])
async def output(ctx, name, state=None, level=None):
    """Set any configured output to a configured state, or to a level from
    0 to 255 if it has a level template. Give exactly one.

    Takes the motion lock. With the supervisor, backlight behaves as
    io.backlight, and led_fan is a request: the reply's level is the blower's
    level after it, which is never below the supervisor's own.
    """
    supervisor = ctx.node.supervisor
    if supervisor is not None and name == LIGHT_OUTPUT:
        return await _light(ctx, state, level, "io.output")
    if supervisor is not None and name == BLOWER_OUTPUT:
        return await supervisor.blower_request(state=state, level=level)
    async with ctx.node.locks["motion"]:
        return await ctx.motion.set_output(name, state=state, level=level)
