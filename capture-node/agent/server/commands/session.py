from ..registry import Opt, command


@command("session.claim", params={"token": Opt(str)}, control=False)
async def claim(ctx, token=None):
    """Become the one controlling client. Others keep read-only access.

    Needs the configured token when server.auth_token is set. The session ends
    on session.release or when this connection closes.
    """
    return ctx.server.claim(ctx.connection, token)


@command("session.release", control=False)
async def release(ctx):
    """Give up control of the node."""
    return ctx.server.release(ctx.connection)
