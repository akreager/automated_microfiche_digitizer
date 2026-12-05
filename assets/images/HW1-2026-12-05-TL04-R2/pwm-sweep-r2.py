"""PWM banding exposure sweep, TL-MFDIG-04 follow-up. Runs inside mfdig-node:

    sudo docker exec -i mfdig-node python3 - NAME < pwm-sweep-r2.py

No motion and no light change. It needs the camera free: serve closes its
session 30 s after the last ROI. Writes /captures/NAME.npz: one green
row-mean profile (sensor columns 1000-2999, 12-bit DN) per frame, plus metadata.

R2 change from the R1 script (pwm-sweep.py): the sensor floors ExposureTime to
whole lines (about 27.6 us), and the R1 acceptance of 40 us failed at 5900 us
in R2, which aborted the run before anything was saved. This version accepts
60 us (about two lines), skips an exposure that never applies with a message,
and always saves the frames it captured.
"""
import random
import sys

import numpy as np
from picamera2 import Picamera2

NAME = sys.argv[1] if len(sys.argv) > 1 else "pwm-sweep"
GAIN = 1.0
FRAMES = 4
TOLERANCE_US = 60  # about two sensor lines
ATTEMPTS = 40
EXPOSURES = [1000, 1500, 2000, 2500, 3000, 3500] + list(range(4000, 6001, 100)) + list(range(10000, 14001, 500))
PACKED_COLS = slice(1500, 4500)  # RAW12 packs 2 pixels in 3 bytes: columns 1000-2999
COLUMNS = ["requested_us", "exposure_us", "analogue_gain", "digital_gain",
           "frame_duration_us", "sensor_timestamp_ns", "black_dn12", "peak_dn12"]


def green_rows(raw):
    a = raw[:, PACKED_COLS].reshape(raw.shape[0], -1, 3).astype(np.uint16)
    even = (a[:, :, 0] << 4) | (a[:, :, 2] & 0x0F)  # sensor columns 0, 2, 4 ...
    odd = (a[:, :, 1] << 4) | (a[:, :, 2] >> 4)     # sensor columns 1, 3, 5 ...
    rows = np.empty(raw.shape[0])
    rows[0::2] = odd[0::2].mean(axis=1)    # BGGR: green at odd columns on even rows
    rows[1::2] = even[1::2].mean(axis=1)   # and at even columns on odd rows
    peak = max(odd[0::2].max(), even[1::2].max())
    return rows, peak


def capture(cam, exposure):
    """Raw frame and metadata once the requested exposure and gain apply, else (None, last md)."""
    md = {}
    for _attempt in range(ATTEMPTS):
        request = cam.capture_request()
        try:
            md = request.get_metadata()
            ok = (abs(md["ExposureTime"] - exposure) <= TOLERANCE_US
                  and abs(md["AnalogueGain"] - GAIN) < 0.05)
            raw = request.make_array("raw") if ok else None
        finally:
            request.release()
        if ok:
            return raw, md
    return None, md


cam = Picamera2()
cam.configure(cam.create_still_configuration(
    main={"size": (1014, 760), "format": "YUV420"},
    raw={"size": (4056, 3040), "format": "SBGGR12_CSI2P"},
    buffer_count=2, queue=False,
    controls={"AeEnable": False, "AwbEnable": False, "ExposureTime": EXPOSURES[0], "AnalogueGain": GAIN}))
cam.start()
profiles, meta = [], []
try:
    for exposure in EXPOSURES:
        for _ in range(FRAMES):
            # A different frame length before each kept frame, so the PWM phase differs per frame.
            duration = random.randint(100500, 103500)
            cam.set_controls({"ExposureTime": exposure, "AnalogueGain": GAIN,
                              "FrameDurationLimits": (duration, duration)})
            raw, md = capture(cam, exposure)
            if raw is None:
                print(f"E {exposure:6d} SKIPPED: last ExposureTime {md.get('ExposureTime')} "
                      f"AnalogueGain {md.get('AnalogueGain')} after {ATTEMPTS} frames", flush=True)
                break
            rows, peak = green_rows(raw)
            black = md.get("SensorBlackLevels", (4096,) * 4)[1] / 16
            profiles.append(rows.astype(np.float32))
            meta.append((exposure, md["ExposureTime"], md["AnalogueGain"], md.get("DigitalGain", 1.0),
                         md.get("FrameDuration", 0), md["SensorTimestamp"], black, peak))
            print(f"E {exposure:6d} actual {md['ExposureTime']:6d} frame {md.get('FrameDuration', 0):6d} "
                  f"mean {rows.mean() - black:7.1f} peak {peak:4d}", flush=True)
finally:
    cam.stop()
    cam.close()
    np.savez_compressed(f"/captures/{NAME}.npz", profiles=np.array(profiles),
                        meta=np.array(meta, dtype=np.float64).reshape(-1, len(COLUMNS)),
                        meta_columns=np.array(COLUMNS))
    print(f"saved /captures/{NAME}.npz ({len(profiles)} frames)", flush=True)
