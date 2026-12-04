# DN-MFDIG-08 — Historical OctoPi Camera Stack Troubleshooting and Preview Trade Study

**Document type:** Design Note  
**Project:** MFDIG — Microfiche Digitizer  
**Status:** Historical / Superseded  
**Recorded:** 2026-11-30  
**Source:** September 2025 ChatGPT camera troubleshooting discussion; terminal logs dated September 21 and 25, 2025.

## 1. Purpose and authority

Preserve missing historical evidence and rationale to avoid repeating abandoned investigations. This is not an installation guide, current compatibility assessment or implementation work order. Current repository architecture and later approved decisions take precedence. CR-MFDIG-01 §4.2 already records the legacy streamer failure and unsuccessful libcamerify investigation. DN-MFDIG-06 §7 records camera ownership and preview lifecycle. This note supplements those records.

## 2. Confirmed standalone camera operation

The test platform was a Raspberry Pi 5 booting OctoPi based on Raspberry Pi OS Bookworm from NVMe, with an official CSI Raspberry Pi HQ camera (IMX477). The original `libcamera-hello` command was not found. The Bookworm-era `rpicam-hello --list-cameras` subsequently returned:

```
Available cameras
-----------------
0 : imx477 [4056x3040 12-bit RGGB] (/base/axi/pcie@1000120000/rp1/i2c@80000/imx477@1a)
    Modes: 'SRGGB10_CSI2P' : 1332x990 [120.05 fps - (696, 528)/2664x1980 crop]
           'SRGGB12_CSI2P' : 2028x1080 [50.03 fps - (0, 440)/4056x2160 crop]
                             2028x1520 [40.01 fps - (0, 0)/4056x3040 crop]
                             4056x3040 [10.00 fps - (0, 0)/4056x3040 crop]
```

Following the suggested headless still test (`rpicam-still -o ~/hq_test.jpg -n`), the operator reported a 1.1 MB JPEG dated September 21 at 18:13. This establishes standalone detection and still-file creation on Pi 5. The image itself was not inspected; resolution, sharpness, exposure and archival PNG output were not verified in this test. Enumerated sensor modes are not measured capture throughput.

The earlier listing of /dev/video0–7 and /dev/video19–35 was not sufficient to establish sensor detection: Pi 5 exposes multiple media pipeline devices. Sensor enumeration and still-file creation are stronger evidence. No cable replacement, manual overlay change or OS reinstall was confirmed as necessary.

## 3. OctoPi packaging blocker

`systemctl enable --now camera-streamer` returned `Failed to enable unit: Unit file camera-streamer.service does not exist.` This establishes absence of the named service, not necessarily absence of a binary or differently named unit.

The operator supplied a May 6 comment from foosel in the upstream octopi-up-to-date repository explaining that camera-streamer would not compile on Bookworm at that time, preventing packaging of an OctoPi 1.1.0 image with the new camera stack. OctoPrint 1.11.0 had taken priority. This is historical upstream context reported by the operator, not a claim about current releases. The original comment URL was not supplied.

The discussion sometimes called the image “1.11”; do not conflate OctoPrint 1.11.0 with OctoPi 1.1.0. The exact installed image build was not independently established. An older pre-Bookworm OctoPi image was considered, with the operator expecting possible incompatibility on Pi 5. No successful downgrade or reinstall was reported.

## 4. Preview failure and alternatives

On September 25, webcamd was active but its child streamer repeatedly failed. The status showed `/root/bin/webcamd` and `sleep 120` rather than a persistent streamer. The child attempted `/dev/video19`, 640 × 480, 10 fps, JPEG, and failed with `init_VideoIn failed`. Daemon liveness did not establish a functioning feed.

| Alternative | Historical disposition |
|---|---|
| Standard OctoPi / webcamd / mjpg_streamer | Actual preview failure; see CR-MFDIG-01. |
| New OctoPi camera-streamer image | Packaging blocker reported at the time; no successful deployment reported. |
| Plain Bookworm + manual OctoPrint + go2rtc | Assistant proposal using rpicam-vid and HTTP preview endpoints; not tested. |
| octoprint_deploy | Operator asked whether it could help; assistant proposed ustreamer with libcamera compatibility layer. No deployment reported. |
| ustreamer + libcamerify | apt could not locate a package named libcamerify. First suggested GitHub download returned HTTP 404 content saved as an executable. Second URL suggested; outcome unconfirmed. |
| Direct still acquisition without preview | Successful JPEG-file creation; later standalone architecture eliminates streamer dependency. |

The historical assistant instructions are not a verified installation procedure. libcamerify is associated with libcamera's V4L2 compatibility layer; failure to locate a package with that exact name does not establish that the wrapper or library cannot be installed through another package. Neither download URL should be treated as verified. Downloading without HTTP failure checking caused the observed 404 shell error. The suggested ustreamer flags and service override were not validated. No successful OctoPrint preview was demonstrated.

The suggested browser-facing stream URL using localhost was inappropriate for remote browser access: localhost resolves to the browser's own host. A relative proxied path such as `/webcam/?action=stream` would have been a candidate if a working backend existed; server-side snapshot URLs have different resolution semantics. No URL change could repair the observed streamer initialization failure.

## 5. Retained design rationale

The operator explicitly stated that preview would only be used briefly in OctoPrint and that actual high-resolution captures could use whichever tools were appropriate. Preview codec, latency, resolution and streamer choice were secondary to reliable archival acquisition. A working preview was not a prerequisite for standalone CSI still capture.

Adapting helper scripts to whichever streamer was installed was a pragmatic workaround, not a requirement to retain webcamd. The camera ownership decision (stop preview once for the entire scan rather than per tile) is already recorded in DN-MFDIG-06. Subsequent removal of live preview and OctoPrint supersedes that service lifecycle entirely.

Do not reuse the historical rpicam-still example containing autofocus flags as a validated command: the official HQ camera with manual microscope optics does not provide motorized lens autofocus. The project's autofocus concept moves the machine Z axis and evaluates sharpness.

## 6. Disposition and evidence boundaries

- Do not reopen OctoPi, webcamd, camera-streamer, go2rtc, octoprint_deploy or libcamerify integration merely to reproduce historical preview.
- Retain separation of archival acquisition from any optional alignment/progress display.
- The Pi 5 standalone JPEG result supplements CR-MFDIG-01 §4.2; pending lossless PNG verification is not resolved by this JPEG test.
- Current capture nodes are Pi 3B+ with CSI HQ cameras and a thin agent; operator interaction and processing reside on the Dell server. The historical Pi 5/NVMe setup is not the current baseline.
- This thread does not qualify current Pi 3B+ OS/container camera access, full-fiche capture, focus performance or archival output. Those require tests under the current architecture, not revival of the old host stack.

## 7. Related documents

- [CR-MFDIG-01 — Camera Stack & Capture Node Hardware Compatibility](CR-MFDIG-01.md)
- [DN-MFDIG-05 — Historical Capture and Processing Design Trade Studies](DN-MFDIG-05.md)
- [DN-MFDIG-06 — Historical Capture Controls, Scan Geometry and Autofocus Decisions](DN-MFDIG-06.md)
- [DN-MFDIG-07 — Historical Klipper, Moonraker and Mainsail Migration Proposal](DN-MFDIG-07.md)
- [Capture node](../capture-node/README.md)
- [Camera agent](../capture-node/agent/camera/README.md)
