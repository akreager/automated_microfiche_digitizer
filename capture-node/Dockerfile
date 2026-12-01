# syntax=docker/dockerfile:1
FROM debian:trixie-slim

# Use the Raspberry Pi archive's keyring to verify its camera packages.
ADD --checksum=sha256:2e727149d7acb8cc7f604e66d0049161039c8aa1eaf1175e54f9e69d963d60e4 \
    https://archive.raspberrypi.com/debian/pool/main/r/raspberrypi-archive-keyring/raspberrypi-archive-keyring_2025.1+rpt1_all.deb /tmp/rpi-keyring.deb
RUN test "$(dpkg --print-architecture)" = arm64 \
    && apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && dpkg-deb -x /tmp/rpi-keyring.deb /tmp/rpi-keyring \
    && install -m 644 /tmp/rpi-keyring/usr/share/keyrings/raspberrypi-archive-keyring.pgp /etc/apt/keyrings/raspberrypi.gpg \
    && echo 'deb [arch=arm64 signed-by=/etc/apt/keyrings/raspberrypi.gpg] https://archive.raspberrypi.com/debian/ trixie main' > /etc/apt/sources.list.d/raspberrypi.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends rpicam-apps-lite python3-serial python3-pil \
    && test -x /usr/bin/rpicam-still \
    && test -s /usr/lib/aarch64-linux-gnu/libcamera/ipa/ipa_rpi_vc4.so \
    && test -s /usr/share/libcamera/ipa/rpi/vc4/imx477.json \
    && python3 -c "import serial; from PIL import Image" \
    && rm -rf /var/lib/apt/lists/* /tmp/rpi-keyring /tmp/rpi-keyring.deb

COPY agent/hw1.py /opt/mfdig/agent/hw1.py
WORKDIR /captures
ENTRYPOINT ["python3", "/opt/mfdig/agent/hw1.py"]
CMD ["--help"]
