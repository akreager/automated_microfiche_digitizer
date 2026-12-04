# syntax=docker/dockerfile:1
FROM debian:trixie-slim

# Use the Raspberry Pi archive's keyring to verify its camera packages.
ADD --checksum=sha256:2e727149d7acb8cc7f604e66d0049161039c8aa1eaf1175e54f9e69d963d60e4 \
    https://archive.raspberrypi.com/debian/pool/main/r/raspberrypi-archive-keyring/raspberrypi-archive-keyring_2025.1+rpt1_all.deb /tmp/rpi-keyring.deb
# rpicam-apps-lite, python3-serial and python3-pil serve the HW1 one-shot commands.
# The command socket adds Picamera2 (persistent ROI stills), NumPy, PyYAML and
# libgpiod (relay). python3-libcamera pins Python 3.13, trixie's default.
RUN test "$(dpkg --print-architecture)" = arm64 \
    && apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && dpkg-deb -x /tmp/rpi-keyring.deb /tmp/rpi-keyring \
    && install -m 644 /tmp/rpi-keyring/usr/share/keyrings/raspberrypi-archive-keyring.pgp /etc/apt/keyrings/raspberrypi.gpg \
    && echo 'deb [arch=arm64 signed-by=/etc/apt/keyrings/raspberrypi.gpg] https://archive.raspberrypi.com/debian/ trixie main' > /etc/apt/sources.list.d/raspberrypi.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends rpicam-apps-lite python3-serial python3-pil \
        python3-picamera2 python3-numpy python3-yaml python3-libgpiod \
    && test -x /usr/bin/rpicam-still \
    && test -s /usr/lib/aarch64-linux-gnu/libcamera/ipa/ipa_rpi_vc4.so \
    && test -s /usr/share/libcamera/ipa/rpi/vc4/imx477.json \
    && python3 -c "import serial, numpy, yaml, gpiod; from PIL import Image; from picamera2 import Picamera2" \
    && rm -rf /var/lib/apt/lists/* /tmp/rpi-keyring /tmp/rpi-keyring.deb

ENV PYTHONPATH=/opt/mfdig PYTHONUNBUFFERED=1
COPY agent /opt/mfdig/agent
COPY tools /opt/mfdig/tools
COPY config /opt/mfdig/config
RUN find /opt/mfdig -name README.md -delete \
    && python3 -m compileall -q /opt/mfdig/agent \
    && python3 -m agent --help >/dev/null
WORKDIR /captures
EXPOSE 5555
ENTRYPOINT ["python3", "-m", "agent"]
CMD ["--help"]
