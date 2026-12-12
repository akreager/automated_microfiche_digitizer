"""Simulated TH0 sources for TP-MFDIG-05 (DN-MFDIG-16 §9.3).

ThermalBox is the light bed as two thermal masses with a dead time on the
inputs. TH0 reads the fast one, the LEDs and their aluminium (a); the slow
one (b) is the glass, the fiche and the frame around them:

    dTa/dt = heat * light/light_ref - (loss_off + loss_blower * blower/255) (Ta - ambient)
             - couple_a (Ta - Tb)
    dTb/dt = couple_b (Ta - Tb) - loss_b (Tb - ambient)

The light heats (a); the blower cools (a) more the faster it runs; (b) soaks
up heat from (a) and loses it slowly to the room. Fitted to TL-MFDIG-05 R1
on HW1 (5015 blower, P128, room 21.5 °C) by tests/fit_thermal_box.py, which
replays R1's recorded light and blower levels: RMS 0.21 °C over 41 minutes,
against 1.12 °C for the first-order lag fitted to TL-MFDIG-03 R2 that this
model replaced (2026-12-11). The two masses give what one could not: the
fast rise, the slow tail while the blower creeps from 162 to 178, and the
rebound when the blower stops after light-off (R1-5).

Closed under the controller at R1's settings (kp 30, ti_s 180, min_level 64)
it overshoots 1.08 °C (R1: 1.12) and meets the warm-up rule at 25.4 min
(R1: 23.8). Cross-check against TL-MFDIG-03 R2, which it was not fitted to:
full blower at P128 settles at 37.4 °C from a 23 °C room (R2: 37.7); blower
off, it reaches 45.6 °C 6.5 minutes after light-on, rising 1.7 °C a minute
(R2: 48.9 °C and 2.3). R1 never ran the blower below 64 with the light on.

Th0Script is a list of (seconds, °C) points, interpolated. A point whose
value is None starts a dropout that lasts until the next point: no reading.

Both answer temperature(now, light_level, blower_level). Time is whatever
clock the caller passes, so a closed loop can run an hour in milliseconds.
"""

from collections import deque


# Fitted to TL-MFDIG-05 R1 (tests/fit_thermal_box.py, 2026-12-11).
R1_FIT = {"heat": 0.1980, "loss_off": 0.001450, "loss_blower": 0.009544, "couple_a": 0.01209,
          "couple_b": 0.003477, "loss_b": 0.001029, "dead_s": 0.49}
PARAMETERS = tuple(R1_FIT)


class ThermalBox:
    def __init__(self, ambient=23.0, start=None, light_ref=128, speed=1.0, **parameters):
        unknown = set(parameters) - set(PARAMETERS)
        if unknown:
            raise TypeError(f"unknown ThermalBox parameters: {sorted(unknown)}")
        for name, value in {**R1_FIT, **parameters}.items():
            setattr(self, name, value)
        self.ambient = ambient
        self.temp = ambient if start is None else start     # TH0: the LEDs (a)
        self.mass = self.temp                                # the slow mass (b)
        self.light_ref = light_ref
        self.speed = speed          # simulated seconds per clock second
        self._now = None
        self._sim = 0.0
        self._inputs = deque()      # (sim time, light, blower), oldest first
        self._applied = (0, 0)

    def _loss(self, blower_level):
        return self.loss_off + self.loss_blower * blower_level / 255

    def equilibrium(self, light_level, blower_level):
        """The temperature TH0 settles at for steady inputs."""
        heat = self.heat * light_level / self.light_ref
        through_mass = self.couple_a * self.loss_b / (self.couple_b + self.loss_b)
        return self.ambient + heat / (self._loss(blower_level) + through_mass)

    def step(self, dt, light_level, blower_level):
        """Advance dt simulated seconds with these inputs; returns TH0."""
        self._inputs.append((self._sim, light_level, blower_level))
        remaining = dt
        while remaining > 0:
            h = min(remaining, 0.5)
            while self._inputs and self._inputs[0][0] <= self._sim - self.dead_s:
                self._applied = self._inputs.popleft()[1:]
            light, blower = self._applied
            bed, mass = self.temp, self.mass
            self.temp += h * (self.heat * light / self.light_ref - self._loss(blower) * (bed - self.ambient)
                              - self.couple_a * (bed - mass))
            self.mass += h * (self.couple_b * (bed - mass) - self.loss_b * (mass - self.ambient))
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
