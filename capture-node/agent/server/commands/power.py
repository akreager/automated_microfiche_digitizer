from ..registry import command


@command("relay.on", lock="power")
async def relay_on(ctx):
    """Energize the controller relay, wait for boot, open serial and initialize.

    Homing is not automatic: run motion.home next.
    """
    return await ctx.node.relay_on()


@command("relay.off", lock="power")
async def relay_off(ctx):
    """Close serial, then de-energize the relay. Clears homed state and faults.

    Does not wait for the motion lock: commands in flight fail with DISCONNECTED.
    """
    return await ctx.node.relay_off()


@command("relay.status", control=False)
async def relay_status(ctx):
    """Whether the relay is energized and the controller is connected."""
    return ctx.node.relay_status()
