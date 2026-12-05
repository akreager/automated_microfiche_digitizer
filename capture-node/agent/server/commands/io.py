"""Controller outputs. Names and lines come from controller.outputs in the
node config, so a new board needs a config change, not a code change."""

from ..registry import Enum, Opt, command


@command("io.backlight", params={"state": Opt(Enum("on", "off")), "level": Opt(int)},
         requires=["relay_on", "controller_ready"], lock="motion")
async def backlight(ctx, state=None, level=None):
    """Switch the backlight on or off, or set a level from 0 (off) to 255.
    Give exactly one. 'on' sends controller.outputs.backlight.on_level."""
    return await ctx.motion.set_output("backlight", state=state, level=level)


@command("io.output", params={"name": str, "state": Opt(str), "level": Opt(int)},
         requires=["relay_on", "controller_ready"], lock="motion")
async def output(ctx, name, state=None, level=None):
    """Set any configured output to a configured state, or to a level from
    0 to 255 if it has a level template. Give exactly one."""
    return await ctx.motion.set_output(name, state=state, level=level)
