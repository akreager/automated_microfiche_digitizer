"""Simulated TH0 sources for TP-MFDIG-05 (DN-MFDIG-16 §9.3).

ThermalBox is the light bed as a first-order lag with dead time, driven by
the light level and the blower level:

    C dT/dt = P(light) - G(blower) (T - ambient)

P scales with the light level and G = G0 (1 + gain * blower / 255). With G0
taken as 1, the constants are fitted to TL-MFDIG-03 R2 on HW1 at P128:

- rise_off 42 °C and tau_off 431 s: with the blower off the box passes 48 °C
  6.5 minutes after the light comes on at 23 °C and is still rising
  2.4 °C a minute (R2: 48.9 °C, 2.3 °C a minute);
- gain 1.857 = 42 / 14.7 - 1: with the blower at 255 it settles at 37.7 °C;
- dead_s 10: the light and blower reach TH0 about 10 s late.

Th0Script is a list of (seconds, °C) points, interpolated. A point whose
value is None starts a dropout that lasts until the next point: no reading.

Both answer temperature(now, light_level, blower_level). Time is whatever
clock the caller passes, so a closed loop can run an hour in milliseconds.
"""

from collections import deque


class ThermalBox:
    def __init__(self, ambient=23.0, start=None, rise_off=42.0, tau_off=431.0, gain=1.857, dead_s=10.0,
                 light_ref=128, speed=1.0):
        self.ambient = ambient
        self.temp = ambient if start is None else start
        self.rise_off = rise_off
        self.tau_off = tau_off
        self.gain = gain
        self.dead_s = dead_s
        self.light_ref = light_ref
        self.speed = speed          # simulated seconds per clock second
        self._now = None
        self._sim = 0.0
        self._inputs = deque()      # (sim time, light, blower), oldest first
        self._applied = (0, 0)

    def equilibrium(self, light_level, blower_level):
        """The temperature the box settles at for steady inputs."""
        heat = self.rise_off * light_level / self.light_ref
        return self.ambient + heat / (1 + self.gain * blower_level / 255)

    def step(self, dt, light_level, blower_level):
        """Advance dt simulated seconds with these inputs; returns TH0."""
        self._inputs.append((self._sim, light_level, blower_level))
        remaining = dt
        while remaining > 0:
            h = min(remaining, 0.5)
            while self._inputs and self._inputs[0][0] <= self._sim - self.dead_s:
                self._applied = self._inputs.popleft()[1:]
            light, blower = self._applied
            target = self.equilibrium(light, blower)
            conductance = 1 + self.gain * blower / 255
            self.temp += h * conductance * (target - self.temp) / self.tau_off
            self._sim += h
            remaining -= h
        return self.temp

    def temperature(self, now, light_level, blower_level):
        if self._now is None:
            self._now = now
        dt = (now - self._now) * self.speed
        self._now = now
        if dt > 0:
            self.step(dt, light_level, blower_level)
        return round(self.temp, 2)


class Th0Script:
    def __init__(self, points, start=None):
        self.points = sorted(points, key=lambda point: point[0])
        self.start = start

    def value(self, t):
        points = self.points
        if t <= points[0][0]:
            return points[0][1]
        for (t0, v0), (t1, v1) in zip(points, points[1:]):
            if t0 <= t < t1:
                if v0 is None:
                    return None
                if v1 is None:
                    return v0
                return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
        return points[-1][1]

    def temperature(self, now, light_level=0, blower_level=0):
        if self.start is None:
            self.start = now
        value = self.value(now - self.start)
        return None if value is None else round(value, 2)


class ConstantTh0:
    def __init__(self, value=23.0):
        self.value = value

    def temperature(self, now, light_level=0, blower_level=0):
        return self.value
