"""Controller outputs. Names and lines come from controller.outputs in the
node config, so a new board needs a config change, not a code change."""

from ..registry import Enum, command


@command("io.backlight", params={"state": Enum("on", "off")},
         requires=["relay_on", "controller_ready"], lock="motion")
async def backlight(ctx, state):
    """Switch the backlight through the 'backlight' output mapping."""
    return await ctx.motion.set_output("backlight", state)


@command("io.output", params={"name": str, "state": str},
         requires=["relay_on", "controller_ready"], lock="motion")
async def output(ctx, name, state):
    """Set any configured output to any configured state."""
    return await ctx.motion.set_output(name, state)
