# Design Note — Alternative Camera Interfaces and Capture Controllers

**Status:** Historical / Superseded  
**Recorded:** 2026-11-30  
**Category:** Hardware Architecture, Image Acquisition  
**Suggested filename:** `alternative-camera-interfaces.md`

## 1. Purpose

This document records an earlier investigation into alternative camera interfaces and the possibility of eliminating the Raspberry Pi as the primary capture controller.

The alternatives discussed here are retained for historical context, preservation of engineering rationale, and avoidance of repeated investigation into previously considered architectures.

This document does not establish new requirements, reopen settled decisions, or supersede the current system architecture.

## 2. Background

During earlier development, an alternative architecture was considered in which a conventional computer would directly control both the motion controller and imaging hardware through USB.

The existing Raspberry Pi High Quality Camera (Sony IMX477) presented a complication because it uses a MIPI CSI-2 interface rather than USB.

Three alternative approaches were identified:

- Replace the Raspberry Pi HQ Camera with a native USB microscope or industrial camera.
- Retain the HQ Camera and use a Raspberry Pi Zero as a dedicated CSI-to-USB bridge.
- Retain the HQ Camera and use a dedicated commercial CSI-to-USB bridge.

The primary motivation was to reduce dependence on Raspberry Pi-specific hardware and camera software without sacrificing image quality or the existing optical assembly.

## 3. Native USB Camera

Replacing the Raspberry Pi HQ Camera with a USB camera would allow image acquisition to occur directly on a conventional computer.

### 3.1 Potential Advantages

- Elimination of a dedicated Raspberry Pi capture controller.
- Reduced dependence on Raspberry Pi-specific camera software.
- Potential use of standardized UVC and V4L2 interfaces.
- Simplified communication between motion control and image acquisition software.
- Potential access to higher-performance computing hardware during capture.
- Greater flexibility in host operating system selection.

### 3.2 Camera Selection Considerations

A replacement camera should be evaluated against the existing IMX477 imaging system rather than against typical consumer USB microscope specifications.

| Parameter | Consideration |
|---|---|
| Native resolution | Comparable to the existing 4056 × 3040, 12.3 MP sensor |
| Sensor size | Compatible with the required optical field of view |
| Pixel size | Suitable for resolving fine microfiche detail |
| Lens mounting | Preferably C-mount or CS-mount |
| Image compression | Uncompressed or lossless acquisition preferred |
| Exposure | Programmatically adjustable and lockable |
| Gain | Programmatically adjustable and lockable |
| White balance | Manual control or ability to disable automatic adjustment |
| Focus | Compatible with mechanically controlled Z-axis autofocus |
| Image processing | Ability to minimize or disable automatic enhancements |
| Interface | USB 3.x preferred for high-resolution acquisition |
| Linux support | UVC/V4L2 or a documented, maintainable SDK |
| Capture control | Deterministic acquisition of fresh frames following motion and settling |
| Optical quality | Adequate center and edge sharpness, distortion, and field flatness |

Advertised digital magnification and interpolated sensor resolution should not be used as meaningful selection criteria.

Consumer USB microscopes frequently prioritize live inspection rather than high-resolution archival image acquisition. Industrial machine-vision cameras with interchangeable optics are potentially better suited to this application.

### 3.3 Application-Specific Considerations

Several common USB microscope selection criteria are not particularly relevant to the digitizer:

- Integrated ring lighting is unnecessary because the microfiche is illuminated using transmitted light.
- High video frame rates are secondary to full-resolution still-image quality and reliable capture timing.
- Long working distances are not inherently required.
- Digital zoom provides no additional recoverable image detail.
- Live video preview is not a required component of the automated capture workflow.

A 4K UHD camera provides approximately 8.3 MP, compared with the existing HQ Camera's 12.3 MP. Assuming equivalent optical coverage and effective resolving power, this represents approximately 33% fewer image pixels per capture.

A replacement camera with lower effective resolution could require a smaller field of view, additional tiles, and increased capture and processing times.

## 4. Raspberry Pi Zero as a Camera Bridge

A Raspberry Pi Zero or Zero 2 W was considered as a dedicated interface between the existing HQ Camera and a USB-connected host computer.

The proposed architecture was:

**IMX477 Camera → MIPI CSI-2 → Raspberry Pi Zero 2 W → USB OTG → Host Computer**

The Raspberry Pi would operate as a USB peripheral rather than as the primary machine controller.

### 4.1 Proposed Implementation

- Connect the HQ Camera using the appropriate Raspberry Pi Zero camera ribbon cable.
- Acquire images using the Raspberry Pi libcamera stack.
- Configure the Raspberry Pi USB OTG interface in peripheral mode.
- Implement a USB Video Class gadget using the Linux USB gadget framework.
- Transfer images from the camera pipeline to the USB gadget interface using a userspace application.
- Expose the resulting camera interface to the host computer.

The Zero 2 W would be preferable to the original Zero for this application because of its greater processing capability.

### 4.2 Potential Advantages

- Reuse of the existing IMX477 sensor.
- Reuse of the existing microscope optics and mounting arrangement.
- Relatively inexpensive additional hardware.
- Potential presentation of the camera as a standardized USB peripheral.
- Separation of camera-specific software from the primary machine controller.

### 4.3 Limitations

- Continued dependence on Raspberry Pi hardware and camera software.
- Additional operating system requiring configuration and maintenance.
- USB 2.0 bandwidth limitations.
- Limited memory and processing resources.
- Additional image buffering and potential capture latency.
- Potential difficulty exposing full camera controls through UVC.
- Potential limitations on full-resolution, uncompressed image transfer.
- Additional startup and communication failure modes.

Configuring a USB gadget does not automatically connect the CSI camera to the USB interface. A functioning userspace capture and streaming implementation is also required.

Full-resolution IMX477 acquisition through this architecture was not demonstrated or benchmarked.

### 4.4 Bandwidth Considerations

Approximate uncompressed image sizes for the existing camera resolution are:

| Image format | Data per frame |
|---|---:|
| 8-bit grayscale | 12.3 MB |
| Packed 12-bit Bayer | 18.5 MB |
| 16-bit Bayer container | 24.7 MB |
| 24-bit RGB | 37.0 MB |

USB 2.0 has a theoretical maximum signaling rate of 480 Mbps, with substantially lower effective application throughput.

Although this may be sufficient for individual still-image transfers, it would limit continuous full-resolution acquisition. Actual performance would depend on the image format, buffering, encoding, and USB gadget implementation.

A dedicated Raspberry Pi camera bridge would therefore require validation before being considered equivalent to the existing native CSI capture arrangement.

### 4.5 Architectural Assessment

Using a Raspberry Pi solely as a camera bridge would not eliminate Raspberry Pi-specific dependencies. Instead, it would relocate those dependencies into a dedicated subsystem while introducing another communication interface.

This approach was identified as technically plausible but was not selected or implemented.

## 5. Dedicated CSI-to-USB Bridge

Commercial camera interface hardware was also considered as a means of connecting the existing HQ Camera directly to a conventional computer.

Arducam USB camera interface boards were identified as a potential product family for investigation.

### 5.1 Potential Advantages

- Retention of the existing IMX477 sensor and optics.
- Potential elimination of the Raspberry Pi entirely.
- Potential access to USB 3.x bandwidth.
- Reduced operating system maintenance compared with a Raspberry Pi-based bridge.
- More compact camera electronics.

### 5.2 Compatibility Considerations

MIPI CSI-2 defines an interface protocol but does not guarantee interoperability between arbitrary camera modules and host interface boards.

A compatible bridge must support:

- The specific IMX477 sensor and Raspberry Pi HQ Camera module.
- The required connector and electrical pinout.
- Sensor power supplies and clocking.
- Sensor initialization and register configuration.
- Full-resolution acquisition modes.
- Required exposure and gain controls.
- Linux-compatible image acquisition.
- Acceptable image formats and bit depths.

Commercial USB camera interface boards may require proprietary SDKs rather than presenting themselves as standard UVC devices.

The Arducam USB3 Camera Shield 2 was mentioned during the original discussion. However, direct compatibility with the existing Raspberry Pi HQ Camera, standard UVC operation, and full-resolution acquisition were not verified.

Earlier statements describing this hardware as a confirmed plug-and-play solution should not be treated as established facts.

### 5.3 CSI-to-HDMI Adapters

CSI-to-HDMI adapters were also mentioned during the original investigation.

Some products marketed as Raspberry Pi camera HDMI adapters simply use an HDMI cable as a physical transport medium for CSI signals. They do not convert the camera output into standard HDMI video.

Such adapters do not independently eliminate the requirement for a compatible CSI host and should not be confused with active video conversion hardware.

## 6. Alternatives Summary

| Architecture | Retains HQ Camera | Eliminates Raspberry Pi | Historical disposition |
|---|---|---|---|
| Native CSI capture on Raspberry Pi | Yes | No | Retained in subsequent project planning |
| Consumer USB microscope | No | Yes | Considered; not selected |
| Industrial USB camera | No | Yes | Potential future alternative |
| Raspberry Pi Zero USB gadget | Yes | No | Considered; not implemented |
| Dedicated CSI-to-USB bridge | Potentially | Yes | Compatibility unverified |

## 7. Relationship to Subsequent Architecture

Subsequent project planning returned to a distributed architecture consisting of:

- Raspberry Pi 3B+ capture nodes.
- Dedicated motion controller hardware.
- Native Raspberry Pi camera acquisition.
- Separate image stitching and processing hardware.
- Containerized application deployment where practical.

This arrangement preserves the existing camera and optical investment while moving computationally intensive image processing away from the capture hardware.

The Raspberry Pi Zero camera bridge and direct USB camera architectures are not active development requirements.

The current repository architecture and subsequent design decisions take precedence over this historical investigation.

## 8. Conditions for Reconsideration

The alternatives documented here should not be reopened without a specific technical or operational justification, such as:

- Discontinuation or unacceptable availability of the existing camera hardware.
- Demonstrated limitations of native CSI image acquisition.
- Unacceptable capture-node reliability or maintenance requirements.
- Availability of a demonstrably superior industrial USB camera.
- A requirement to consolidate capture and processing hardware.
- A measurable reduction in per-machine cost or complexity without sacrificing image quality.

Any proposed replacement should be evaluated against actual microfiche captures rather than advertised microscope magnification, video resolution, or frame rate.

## 9. Conclusions

The investigation identified several technically plausible alternatives to native Raspberry Pi camera acquisition, but none was demonstrated to provide a sufficient advantage to justify replacing the existing imaging architecture.

The principal lessons retained from this investigation are:

- Camera interface standardization should not come at the expense of archival image quality.
- Consumer USB microscopes are not necessarily suitable replacements for interchangeable-lens imaging systems.
- A Raspberry Pi-based USB camera bridge relocates rather than eliminates Raspberry Pi dependencies.
- CSI-to-USB compatibility must be verified at the sensor, module, firmware, and software levels.
- Full-resolution still-image acquisition and deterministic capture control are more important than live video performance.

## 10. Provenance and Verification

This note consolidates the historical discussion concerning USB microscopes, Raspberry Pi Zero camera bridging, and commercial CSI-to-USB interfaces.

Technical qualifications have been added where the original discussion contained unverified compatibility claims or recommendations more appropriate to general-purpose microscopy than microfiche digitization.

The project conversation history was available during preparation. However, the Automated Microfiche Digitizer repository was not accessible through the available GitHub connection. Consequently, duplication against existing repository documentation, exact design-note numbering, and repository-specific formatting conventions could not be verified.

No hardware compatibility testing or performance benchmarking was performed as part of this investigation. No repository files were modified.