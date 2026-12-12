"""Semantic motion API over one serial link.

Commands use this class only. It owns the serial writer, ok flow control,
timeouts, homed state, soft limits and fault latching. Dialects supply the
firmware-specific lines.

Rules carried from AGENTS.md and DN-MFDIG-11:
- 'ok' means the line was accepted. Arrival is confirmed separately: the
  dialect's completion barrier, then a fresh position report that matches the
  planned target.
- Alarm, reset, disconnect, timeout or a position mismatch latches a fault.
  Motion is refused until the operator homes again or cycles the relay. The
  node never unlocks, resumes or rehomes by itself.
- A reply can be lost on the link (TL-MFDIG-04 finding 13). When a line gets
  no ok and no keepalive for reply_silence_s, the controller resynchronises
  behind a sync marker that the firmware echoes in order. An idempotent line
  is resent first and resolved by the resend's reply; any other line latches
  LOST_REPLY, because its outcome is unknown.
- A temperature report is never a reply (DN-MFDIG-16 9.2). Readings, from
  reports or from a query's ok line, go to temperature_listener.
"""

import asyncio
from contextlib import asynccontextmanager
import logging

import serial

from .. import clock, errors
from ..errors import CommandError
from ..nodeconfig import OUTPUT_LEVEL_MAX
from . import dialects
from .dialects import Kind
from .link import SerialLink


log = logging.getLogger("mfdig.motion")

AXES = ("x", "y", "z")


class _Tx:
    def __init__(self, line, timeout, fault_on_error):
        self.line = line
        self.timeout = timeout
        self.fault_on_error = fault_on_error
        self.future = asyncio.get_running_loop().create_future()
        self.lines = []
        self.error = None
        self.answered = False   # the controller sent this line's final reply
        self.deadline = None
        self.cap = None
        self.sent = None        # loop time the line was written
        self.heard = None       # loop time of the last keepalive for it (or the write)

    def resolve(self):
        if not self.future.done():
            self.future.set_result(self.lines)

    def fail(self, code, message):
        if not self.future.done():
            self.future.set_exception(CommandError(code, message, line=self.line))


class _Recovery:
    """Replies read while a sync marker is outstanding.

    Each ok before the marker's echo closes one reply: the lines and any
    error since the previous ok. The serial protocol is first in, first out,
    so those replies belong to the stalled line, its resend and any stop
    issued while it was in flight, in that order.
    """

    def __init__(self, echo, deadline, cap):
        self.echo = echo
        self.deadline = deadline
        self.cap = cap
        self.replies = []
        self.marker_seen = False
        self.done = asyncio.get_running_loop().create_future()
        self._lines = []
        self._error = None

    def on_line(self, kind, detail, line):
        if kind is Kind.OK:
            if self.marker_seen:
                self.done.set_result(None)
            else:
                self.replies.append((self._lines, self._error))
                self._lines, self._error = [], None
        elif self.marker_seen:
            pass        # a line between the echo and its ok is not a reply
        elif kind is Kind.INFO and line == self.echo:
            self.marker_seen = True
        elif kind is Kind.ERROR:
            self._error = detail
        elif kind is Kind.INFO:
            self._lines.append(line)


class MotionController:
    def __init__(self, config, emit=lambda name, data: None, link_factory=SerialLink):
        self.config = config
        self.cfg = config.controller
        self.limits = config.limits
        self.positions = config.positions
        self.feeds = config.feeds
        self.dialect = dialects.create(self.cfg.dialect)
        self._emit = emit
        self._link_factory = link_factory
        self._link = None
        self.connected = False
        self.firmware = None
        self.homed = set()
        self.fault = None
        self.planned = None
        self.confirmed = None
        self.last_z_dir = 0
        self.last_completion_ns = None
        self._queue = None
        self._writer = None
        self._current = None
        self._extra_oks = 0
        self._extra_ok_event = None
        self._status_waiters = []
        self._epoch = 0
        self._active = 0
        self._unconfirmed = False
        self._booting = False
        self._closing = False
        self._expect_reset = False
        self._recoverable = self.dialect.sync_marker(0) is not None
        self._recovery = None
        self._sync_n = 0
        self.lost_replies = 0   # recoveries run since the agent started
        self.temperature_listener = None    # called with each reading in °C

    # ----------------------------------------------------------------- state

    @property
    def moving(self):
        """True while a motion command runs or an unwaited move is unconfirmed."""
        return self._active > 0 or self._unconfirmed

    def snapshot(self):
        return {
            "dialect": self.dialect.name,
            "connected": self.connected,
            "firmware": self.firmware,
            "homed": sorted(self.homed),
            "fault": self.fault,
            "planned": self.planned,
            "confirmed": self.confirmed,
            "moving": self.moving,
            "lost_replies": self.lost_replies,
        }

    def _set_homed(self, axes):
        if set(axes) != self.homed:
            self.homed = set(axes)
            self._emit("homed", {"axes": sorted(self.homed)})

    def latch(self, code, message, **details):
        """Latch a fault decided outside the controller, such as LIGHT_OFF_TIMEOUT
        or a supervisor cutoff; details (the last TH0 reading, say) stay in the
        fault. It replaces any earlier fault, which stays in the log."""
        self.fault = None
        self._latch(code, message, details)

    def _latch(self, code, message, details=None):
        """Record a fault, distrust position and abort everything in flight."""
        self._epoch += 1
        self.planned = None
        self._set_homed(())
        if self.fault is None:
            self.fault = {"code": code, "message": message, **(details or {})}
            log.error("fault latched: %s: %s", code, message)
            self._emit("alarm", dict(self.fault))
        self._fail_all(code, message)

    def _fail_all(self, code, message):
        if self._current is not None:
            self._current.fail(code, message)
        if self._queue is not None:
            while not self._queue.empty():
                self._queue.get_nowait().fail(code, message)
        for waiter in self._status_waiters:
            if not waiter.done():
                waiter.set_exception(CommandError(code, message))
        self._status_waiters.clear()

    # ------------------------------------------------------------ connection

    async def connect(self):
        if self.connected:
            return
        loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()
        self._extra_ok_event = asyncio.Event()
        self._extra_oks = 0
        self._closing = False
        self._link = self._link_factory(self._on_line, self._on_lost)
        deadline = loop.time() + max(self.cfg.command_timeout_s, 1.0)
        while True:
            try:
                self._link.open(self.cfg.port, self.cfg.baud)
                break
            except (OSError, serial.SerialException) as error:
                # The controller enumerates on USB only after the relay powers it.
                if loop.time() >= deadline:
                    raise CommandError(errors.DISCONNECTED, f"cannot open {self.cfg.port}: {error}") from None
                await asyncio.sleep(0.25)
        self.connected = True
        self._booting = True
        self._writer = asyncio.create_task(self._write_loop(), name="serial-writer")
        try:
            await asyncio.sleep(self.cfg.connect_settle_s)
            self._link.discard_input()
            self._booting = False
            for line in self.dialect.init_sequence():
                await self._send(line)
            await self._check_sync_marker()
            self.firmware = self.dialect.parse_identity(await self._send(self.dialect.identify()))
        except BaseException:
            await self.disconnect("connect failed")
            raise
        self.fault = None
        self.planned = None
        self.confirmed = None
        self._set_homed(())
        log.info("controller connected: %s (%s)", self.firmware, self.dialect.name)
        self._emit("controller", {"connected": True, "firmware": self.firmware})

    async def _check_sync_marker(self):
        """Prove at connect that the firmware echoes the recovery marker."""
        self._sync_n = 0
        marker = self.dialect.sync_marker(0)
        if marker is None:
            return
        line, echo = marker
        try:
            lines = await self._send(line)
        except CommandError as error:
            if error.code != errors.CONTROLLER_ERROR:
                raise
            lines, detail = (), error.message
        else:
            detail = "no echo before its ok"
        if echo not in lines:
            raise CommandError(errors.CONTROLLER_ERROR,
                               f"the controller did not answer {line!r} with {echo!r} ({detail}); "
                               "lost-reply recovery needs M118", line=line)
        log.debug("sync marker %r echoed", line)

    async def disconnect(self, reason="disconnect", keep_fault=False):
        """Close the link deliberately (for example before the relay drops).
        Clears the latched fault unless keep_fault is true."""
        self._closing = True
        self._epoch += 1
        self._fail_all(errors.DISCONNECTED, f"controller link closed: {reason}")
        if self._writer is not None:
            self._writer.cancel()
            try:
                await self._writer
            except asyncio.CancelledError:
                pass
            self._writer = None
        if self._link is not None:
            self._link.close()
            self._link = None
        # A line queued while the writer was being stopped would wait forever.
        self._fail_all(errors.DISCONNECTED, f"controller link closed: {reason}")
        was_connected = self.connected
        self.connected = False
        self._unconfirmed = False
        self.planned = None
        self.confirmed = None
        self._set_homed(())
        if not keep_fault:
            self.fault = None
        if was_connected:
            self._emit("controller", {"connected": False, "reason": reason})

    def _on_lost(self, reason):
        if self._closing:
            return
        self.connected = False
        self._latch(errors.DISCONNECTED, reason)
        self._emit("disconnected", {"reason": reason})
        if self._writer is not None:
            self._writer.cancel()
            self._writer = None

    # --------------------------------------------------------------- reading

    def _on_line(self, line):
        log.debug("RX %s", line)
        if self._booting:
            return
        kind, detail = self.dialect.classify(line)
        if kind is Kind.TEMPERATURE or kind is Kind.OK:
            reading = detail if kind is Kind.TEMPERATURE else self.dialect.parse_temperature(line)
            if reading is not None:
                self._temperature(reading)
            if kind is Kind.TEMPERATURE:
                return      # never part of the reply in flight or of a recovery
        recovery = self._recovery
        if recovery is not None and not recovery.done.done() and kind not in (Kind.ALARM, Kind.RESET):
            if kind is Kind.BUSY:
                now = asyncio.get_running_loop().time()
                recovery.deadline = min(max(recovery.deadline, now + self.cfg.command_timeout_s), recovery.cap)
            else:
                recovery.on_line(kind, detail, line)
                if recovery.done.done() and self._current is not None:
                    # The marker's ok ends the stalled line's replies. A later ok,
                    # such as a stop's, is not part of it.
                    self._current.answered = True
            return
        tx = self._current
        if tx is not None and tx.answered:
            # The write loop clears _current only when it next runs. A line
            # read in the same batch as the reply, such as the extra ok of a
            # stop, is not part of the answered line (TL-MFDIG-04 finding 2).
            # A line failed early (by a fault) still owes its ok and keeps it.
            tx = None
        if kind is Kind.OK:
            if tx is not None:
                tx.answered = True
                if tx.error:
                    tx.fail(errors.CONTROLLER_ERROR, tx.error)
                else:
                    tx.resolve()
            elif self._extra_oks:
                self._extra_oks -= 1
                if not self._extra_oks:
                    self._extra_ok_event.set()
            else:
                log.warning("unexpected ok with no command in flight")
        elif kind is Kind.ERROR:
            if tx is None:
                log.warning("controller error with no command in flight: %s", detail)
                return
            tx.error = detail
            if self.dialect.error_terminates:
                tx.answered = True
                tx.fail(errors.CONTROLLER_ERROR, detail)
        elif kind is Kind.ALARM:
            self._latch(errors.FAULTED, f"controller alarm: {detail}")
        elif kind is Kind.RESET:
            if self._expect_reset:
                self._expect_reset = False
                self._fail_all(errors.STOPPED, "motion stopped and discarded")
            else:
                self._latch(errors.FAULTED, f"controller reset unexpectedly: {detail}")
        elif kind is Kind.BUSY:
            if tx is not None and tx.deadline is not None:
                now = asyncio.get_running_loop().time()
                tx.heard = now
                tx.deadline = min(max(tx.deadline, now + self.cfg.command_timeout_s), tx.cap)
        elif kind is Kind.STATUS:
            waiters, self._status_waiters = self._status_waiters, []
            for waiter in waiters:
                if not waiter.done():
                    waiter.set_result(line)
        elif tx is not None:
            tx.lines.append(line)

    def _temperature(self, reading):
        listener = self.temperature_listener
        if listener is None:
            return
        try:
            listener(reading)
        except Exception:
            log.exception("temperature listener failed")

    # --------------------------------------------------------------- writing

    async def _write_loop(self):
        loop = asyncio.get_running_loop()
        while True:
            tx = await self._queue.get()
            if tx.future.done():
                continue
            if self._extra_oks:
                # A stop line will still be acknowledged. Wait for that ok so it
                # cannot be taken as the reply to the next line.
                self._extra_ok_event.clear()
                try:
                    await asyncio.wait_for(self._extra_ok_event.wait(), self.cfg.command_timeout_s)
                except TimeoutError:
                    log.warning("stop acknowledgement did not arrive; continuing")
                    self._extra_oks = 0
            self._current = tx
            try:
                log.debug("TX %s", tx.line)
                self._link.write((tx.line + "\n").encode("ascii"))
                start = loop.time()
                tx.sent = tx.heard = start
                tx.deadline = start + tx.timeout
                tx.cap = start + max(tx.timeout, self.cfg.home_timeout_s)
                while not tx.future.done():
                    now = loop.time()
                    if now >= tx.deadline:
                        self._latch(errors.TIMEOUT,
                                    f"no reply to {tx.line!r} within {tx.timeout:g} s; outcome unknown")
                        break
                    wake = tx.deadline
                    if self._recoverable:
                        silent_until = tx.heard + self.cfg.reply_silence_s
                        if now >= silent_until:
                            await self._recover(tx)
                            break
                        wake = min(wake, silent_until)
                    await asyncio.wait({tx.future}, timeout=wake - now)
            except (OSError, serial.SerialException) as error:
                self._on_lost(f"serial write failed: {error}")
            except Exception as error:
                # Anything else would end this task with the line unanswered
                # and every later line queued behind it.
                log.exception("serial writer failed on %r", tx.line)
                self._on_lost(f"serial write failed: {type(error).__name__}: {error}")
            finally:
                self._current = None

    async def _recover(self, tx):
        """Resynchronise after a lost reply (TL-MFDIG-04 finding 13).

        Resend the line if it is idempotent, then send a sync marker. When the
        marker's echo and ok arrive, every earlier line has run: resolve the
        line with the resend's reply, or latch LOST_REPLY. No echo within
        command_timeout_s (extended by keepalives) latches TIMEOUT.
        """
        loop = asyncio.get_running_loop()
        self.lost_replies += 1
        self._sync_n += 1
        marker, echo = self.dialect.sync_marker(self._sync_n)
        resend = self.dialect.idempotent(tx.line)
        start = loop.time()
        log.warning("no reply or keepalive to %r for %.1f s; %s", tx.line, start - tx.heard,
                    f"resending it, then {marker!r}" if resend else f"sending {marker!r} without a resend")
        recovery = _Recovery(echo, start + self.cfg.command_timeout_s,
                             start + max(tx.timeout, self.cfg.home_timeout_s))
        # Stops sent while the line was in flight are acknowledged before the marker.
        stop_oks = self._extra_oks
        self._recovery = recovery
        try:
            for line in ([tx.line] if resend else []) + [marker]:
                log.debug("TX %s", line)
                self._link.write((line + "\n").encode("ascii"))
            while not recovery.done.done():
                if tx.future.done():
                    return      # an alarm, reset or disconnect latched meanwhile
                remaining = recovery.deadline - loop.time()
                if remaining <= 0:
                    break
                await asyncio.wait({recovery.done, tx.future}, timeout=remaining,
                                   return_when=asyncio.FIRST_COMPLETED)
        finally:
            self._recovery = None
        replies = recovery.replies
        stop_oks = min(stop_oks, len(replies))
        if stop_oks:
            self._extra_oks -= stop_oks
            if not self._extra_oks:
                self._extra_ok_event.set()
        own = len(replies) - stop_oks
        surplus = max(own - 1, 0) if resend else own
        recovered = recovery.done.done() and resend and own >= 1
        ms = (loop.time() - tx.sent) * 1000
        self._emit("controller", {"kind": "lost_reply", "line": tx.line, "resent": resend,
                                  "surplus_oks": surplus, "ms": round(ms, 1), "recovered": recovered})
        if not recovery.done.done():
            self._latch(errors.TIMEOUT, f"no reply to {tx.line!r} and no echo of {marker!r} within "
                                        f"{self.cfg.command_timeout_s:g} s; outcome unknown")
        elif not resend:
            self._latch(errors.LOST_REPLY, f"the reply to {tx.line!r} was lost and its outcome is unknown; "
                                           "home to clear")
        elif not recovered:
            self._latch(errors.LOST_REPLY, f"no reply to {tx.line!r} or to its resend before {echo!r}; "
                                           "outcome unknown; home to clear")
        else:
            log.info("lost reply recovered: %r resent, %d surplus ok(s) discarded, %.1f ms after it was sent",
                     tx.line, surplus, ms)
            tx.lines, tx.error = replies[-1]
            tx.answered = True
            if tx.error:
                tx.fail(errors.CONTROLLER_ERROR, tx.error)
            else:
                tx.resolve()

    async def _send(self, line, timeout=None, fault_on_error=False, epoch=None):
        if not self.connected or self._queue is None or self._closing:
            raise CommandError(errors.CONTROLLER_NOT_READY, "controller is not connected")
        tx = _Tx(line, timeout or self.cfg.command_timeout_s, fault_on_error)
        self._queue.put_nowait(tx)
        try:
            lines = await tx.future
        except CommandError as error:
            if fault_on_error and error.code == errors.CONTROLLER_ERROR:
                self._latch(errors.FAULTED, f"controller rejected {line!r}: {error.message}")
            raise
        if epoch is not None and epoch != self._epoch:
            raise CommandError(errors.STOPPED, "motion was stopped")
        return lines

    def _write_now(self, data):
        if self._link is None:
            return
        try:
            self._link.write(data)
            log.debug("TX(rt) %r", data)
        except (OSError, serial.SerialException) as error:
            self._on_lost(f"serial write failed: {error}")

    async def _realtime_status(self):
        loop = asyncio.get_running_loop()
        waiter = loop.create_future()
        self._status_waiters.append(waiter)
        self._write_now(self.dialect.position_query())
        try:
            line = await asyncio.wait_for(waiter, self.cfg.command_timeout_s)
        except TimeoutError:
            self._latch(errors.TIMEOUT, "no status report from the controller")
            raise CommandError(errors.TIMEOUT, "no status report from the controller") from None
        return self.dialect.parse_position([line])

    async def _status(self):
        if self.dialect.realtime_position_query:
            return await self._realtime_status()
        return self.dialect.parse_position(await self._send(self.dialect.position_query()))

    async def raw_status(self):
        """Report state without asserting completion (used while connecting)."""
        self._require_connected()
        status = await self._status()
        return {"state": status.state if status else None, "position": status.position if status else None}

    # ------------------------------------------------------------ guarding

    def _require_connected(self):
        if not self.connected:
            raise CommandError(errors.CONTROLLER_NOT_READY, "controller is not connected")

    def _require_ready(self, axes):
        self._require_connected()
        if self.fault:
            raise CommandError(errors.FAULTED, "a controller fault is latched; home or cycle the relay",
                               fault=self.fault)
        missing = [axis for axis in axes if axis not in self.homed]
        if missing:
            raise CommandError(errors.NOT_HOMED, f"axes not homed: {', '.join(missing).upper()}")

    def _check_limits(self, target):
        for axis, value in target.items():
            low, high = self.limits[axis]
            if not low <= value <= high:
                raise CommandError(errors.OUT_OF_LIMITS,
                                   f"{axis.upper()}{value:g} is outside the soft limits [{low:g}, {high:g}] mm",
                                   axis=axis, value=value, limits=[low, high])

    def _check_feed(self, feed, axes):
        limit = self.feeds["max_z"] if set(axes) == {"z"} else self.feeds["max_xy"]
        if not 0 < feed <= limit:
            raise CommandError(errors.OUT_OF_LIMITS, f"feed {feed:g} mm/min is outside (0, {limit:g}]")

    @asynccontextmanager
    async def operation(self):
        self._active += 1
        try:
            yield self._epoch
        finally:
            self._active -= 1

    # ------------------------------------------------------------- motion

    async def wait_idle(self, timeout=None, epoch=None):
        """Block until motion is complete and the reported position is fresh.

        Returns (position, completion timestamp in CLOCK_BOOTTIME ns).
        """
        self._require_connected()
        if self.fault:
            raise CommandError(errors.FAULTED, "a controller fault is latched", fault=self.fault)
        timeout = timeout or self.cfg.motion_timeout_s
        for line in self.dialect.completion_lines():
            await self._send(line, timeout=timeout, fault_on_error=True, epoch=epoch)
        completed = clock.now_ns()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.cfg.command_timeout_s
        while True:
            status = await self._status()
            if epoch is not None and epoch != self._epoch:
                raise CommandError(errors.STOPPED, "motion was stopped")
            if status is None or status.position is None:
                self._latch(errors.POSITION_MISMATCH, "controller did not report a usable position")
                raise CommandError(errors.POSITION_MISMATCH, "controller did not report a usable position")
            if self.dialect.is_alarm(status):
                self._latch(errors.FAULTED, f"controller in {status.state}")
                raise CommandError(errors.FAULTED, f"controller in {status.state}")
            if self.dialect.is_idle(status):
                break
            if loop.time() >= deadline:
                self._latch(errors.TIMEOUT, f"controller still {status.state} after its completion barrier")
                raise CommandError(errors.TIMEOUT, "controller did not report idle")
            await asyncio.sleep(self.cfg.status_poll_s)
        position = status.position
        if self.planned is not None:
            tolerance = self.cfg.position_tolerance_mm
            off = {axis: position[axis] - self.planned[axis] for axis in AXES
                   if abs(position[axis] - self.planned[axis]) > tolerance}
            if off:
                message = f"reported position {position} differs from planned {self.planned}"
                self._latch(errors.POSITION_MISMATCH, message)
                raise CommandError(errors.POSITION_MISMATCH, message, reported=position, planned=self.planned)
        if self.planned is None:
            self.planned = dict(position)
        # planned keeps the exact commanded target; reports may be rounded
        # (Marlin M114 prints two decimals).
        self.confirmed = dict(position)
        self.last_completion_ns = completed
        self._unconfirmed = False
        return dict(position), completed

    async def home(self, axes=AXES, travel=True):
        """Home the given axes. This is the explicit recovery from a fault.

        After a full home, and when travel is true, the machine then moves to
        the configured positions.after_home in the same stop epoch, so a stop
        during homing or the travel aborts both. Returns the final position.
        """
        self._require_connected()
        axes = tuple(axis for axis in AXES if axis in axes)
        async with self.operation():
            if self.fault:
                log.warning("operator homing clears latched fault %s", self.fault)
            self.fault = None
            self._epoch += 1
            epoch = self._epoch
            self.planned = None
            self._set_homed(self.homed - set(axes))
            for line in self.dialect.home(axes):
                await self._send(line, timeout=self.cfg.home_timeout_s, fault_on_error=True, epoch=epoch)
            position, completed = await self.wait_idle(epoch=epoch)
            self.last_z_dir = 0
            self._set_homed(self.homed | set(axes))
            target = self.after_home_target(axes) if travel else None
            if target is not None:
                feed = self.feeds["move_xy"]
                self._check_feed(feed, tuple(target))
                self._check_limits(target)
                log.info("homed; travelling to positions.after_home %s", target)
                position, completed = await self._run(self.dialect.move_abs(target, feed), target, epoch, wait=True)
            return position, completed

    def after_home_target(self, axes):
        """The post-home position, or None for a partial home or none configured."""
        if set(axes) != set(AXES):
            return None
        target = self.positions.get("after_home")
        return dict(target) if target is not None else None

    async def _ensure_planned(self, epoch):
        if self.planned is None:
            await self.wait_idle(epoch=epoch)

    async def move(self, target, feed=None, wait=True, approach_below_mm=None):
        """Absolute machine-coordinate move. target is {axis: mm}.

        With approach_below_mm, the final Z travel is always upward: a target
        below (or level with, after a downward move) the current Z is reached
        by first going approach_below_mm under it. Both moves share one stop
        epoch, so a stop between them aborts the second.
        """
        target = {axis: float(value) for axis, value in target.items() if value is not None}
        if not target:
            raise CommandError(errors.INVALID_PARAMS, "give at least one of x, y, z")
        axes = tuple(target)
        self._require_ready(axes)
        if feed is None:
            feed = self.feeds["move_z"] if axes == ("z",) else self.feeds["move_xy"]
        self._check_feed(feed, axes)
        self._check_limits(target)
        async with self.operation() as epoch:
            await self._ensure_planned(epoch)
            if approach_below_mm is not None and "z" in target:
                current = self.planned["z"]
                level = abs(target["z"] - current) < 1e-6
                if target["z"] < current - 1e-6 or (level and self.last_z_dir != 1):
                    below = dict(target, z=target["z"] - approach_below_mm)
                    self._check_limits(below)
                    await self._run(self.dialect.move_abs(below, feed), below, epoch, wait=False)
            lines = self.dialect.move_abs(target, feed)
            return await self._run(lines, target, epoch, wait)

    async def jog(self, axis, distance, feed=None, wait=True):
        """Relative move of one axis, checked against the soft limits."""
        self._require_ready((axis,))
        if feed is None:
            feed = self.feeds["jog_z"] if axis == "z" else self.feeds["jog_xy"]
        self._check_feed(feed, (axis,))
        async with self.operation() as epoch:
            await self._ensure_planned(epoch)
            target = {axis: self.planned[axis] + float(distance)}
            self._check_limits(target)
            lines = self.dialect.jog(axis, float(distance), feed)
            return await self._run(lines, target, epoch, wait)

    async def _run(self, lines, target, epoch, wait):
        before = dict(self.planned)
        for line in lines:
            await self._send(line, fault_on_error=True, epoch=epoch)
        self.planned.update(target)
        if "z" in target and target["z"] != before["z"]:
            self.last_z_dir = 1 if target["z"] > before["z"] else -1
        if not wait:
            self._unconfirmed = True
            return dict(self.planned), None
        return await self.wait_idle(epoch=epoch)

    async def position(self):
        """Fresh confirmed position. Waits for motion to finish first."""
        self._require_connected()
        async with self.operation() as epoch:
            position, _ = await self.wait_idle(epoch=epoch)
            return position

    async def stop(self, reason="stop requested"):
        """Stop motion now. Bypasses the line queue and every lock."""
        self._epoch += 1
        if not self.connected or self._link is None:
            return {"sent": False}
        was_moving = self.moving
        log.warning("stopping motion (%s): %s", "moving" if was_moving else "idle", reason)
        if self.dialect.stop_extra_ok:
            self._extra_oks += 1
        self._write_now(self.dialect.stop_bytes())
        self._unconfirmed = False
        trusted = self.dialect.stop_preserves_position or not was_moving
        if not trusted:
            # Steppers stopped without deceleration; steps may have been lost.
            self._set_homed(())
        if self.dialect.realtime_position_query:
            await self._discard_hold()
        self.planned = None
        return {"sent": True, "position_trusted": trusted}

    async def _discard_hold(self):
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.cfg.motion_timeout_s
        while True:
            status = await self._realtime_status()
            if not self.dialect.needs_hold_cancel(status):
                return
            if self.dialect.hold_complete(status):
                break
            if loop.time() >= deadline:
                self._latch(errors.TIMEOUT, "feed hold did not complete")
                return
            await asyncio.sleep(self.cfg.status_poll_s)
        # Motion is at rest, so a soft reset discards the held moves without
        # losing position.
        self._expect_reset = True
        self._write_now(self.dialect.hold_cancel_bytes())

    # -------------------------------------------- supervisor lines (no lock)

    async def _dialect_line(self, line, what):
        if line is None:
            raise CommandError(errors.CONTROLLER_ERROR, f"the {self.dialect.name} dialect has no {what}")
        return await self._send(line)

    async def report_temperature(self, interval_s):
        """Start the firmware's temperature reports every interval_s (0 stops them)."""
        return await self._dialect_line(self.dialect.temperature_report(interval_s), "temperature reports")

    async def query_temperature(self):
        """Ask for a reading now. It reaches temperature_listener."""
        return await self._dialect_line(self.dialect.temperature_query(), "temperature query")

    async def set_stepper_idle_timeout(self, seconds):
        """Set when the firmware drops the steppers' holding current (0: never)."""
        return await self._dialect_line(self.dialect.stepper_idle_timeout(seconds), "stepper idle timeout")

    async def set_output(self, name, state=None, level=None):
        """Send a configured output's lines for a named state, or for a level
        from 0 (the off lines) to OUTPUT_LEVEL_MAX through its level template."""
        if (state is None) == (level is None):
            raise CommandError(errors.INVALID_PARAMS, "give exactly one of state or level")
        if level is not None and not 0 <= level <= OUTPUT_LEVEL_MAX:
            raise CommandError(errors.INVALID_PARAMS, f"level must be from 0 to {OUTPUT_LEVEL_MAX}", param="level")
        self._require_connected()
        output = self.cfg.outputs.get(name)
        if state is not None:
            lines = self.dialect.set_output(name, state, self.cfg.outputs)
            missing = f"output '{name}' has no '{state}' mapping in the config"
            if output is not None and output.level is not None:
                level = {"on": output.on_level, "off": 0}.get(state)
        else:
            lines = self.dialect.set_output_level(name, level, self.cfg.outputs)
            missing = f"output '{name}' has no level template in the config"
            state = "off" if level == 0 else "on"
        if lines is None:
            raise CommandError(errors.UNKNOWN_OUTPUT, missing,
                               configured={key: sorted(value.states) + (["level"] if value.level else [])
                                           for key, value in self.cfg.outputs.items()})
        replies = []
        for line in lines:
            replies.extend(await self._send(line))
        return {"output": name, "state": state, "level": level, "sent": lines, "reply": replies}
