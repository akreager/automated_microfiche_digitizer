# DN-MFDIG-07 — Historical Klipper, Moonraker and Mainsail Migration Proposal

**Document type:** Design Note  
**Project:** MFDIG — Microfiche Digitizer  
**Status:** Historical / Superseded  
**Recorded:** 2026-11-30  
**Source:** ChatGPT discussion on adapting the OctoPrint capture plugin v4 to Klipper and Mainsail.

## 1. Purpose and authority

Preserve the intermediate migration proposal to avoid re-litigating abandoned host software and interface choices. This is not a firmware selection, implementation specification, test result or work order. Current repository documentation and later approved decisions take precedence.

Comparison sources: main branch documentation register, root README, DN-MFDIG-05, DN-MFDIG-06, CR-MFDIG-01, capture-node README and motion-agent README. The earlier spreadsheet, capture geometry, autofocus, power, camera ownership and plugin packaging history is already covered by DN-MFDIG-05/06 and is not duplicated here.

## 2. Historical question and outcome

After reviewing the v4 OctoPrint plugin source, the operator asked whether it could be adapted to Klipper and Mainsail instead of Marlin and OctoPrint. The assistant proposed a migration; the visible thread ends with implementation options, not an operator selection or a completed port. No Klipper/Moonraker/Mainsail compatibility test or deployment was reported in this thread. No specific firmware-performance rationale was supplied by the operator.

The current repository describes a thin Python capture agent on each Pi 3B+, direct serial G-code communication via pyserial, and centralized operator interaction on the processing server. That architecture supersedes the proposed node-local web interface. This does not establish that Klipper firmware itself is permanently rejected; firmware selection is a separate decision.

## 3. Alternatives considered

| Alternative | Historical rationale | Disposition |
|---|---|---|
| Standalone Flask/FastAPI capture web service using Moonraker, linked from Mainsail or Fluidd | Assistant recommendation: retain capture logic without maintaining a frontend fork. | Superseded by thin capture nodes without local web servers. |
| Fork Mainsail or Fluidd and add a dedicated capture view | Tighter integration but requires frontend changes and ongoing maintenance. | Proposed only; not selected or implemented. |
| Serve a separate static page through the existing host web server and link to it | Intermediate integration effort; still relies on a node-local web stack. | Proposed only; superseded. |
| Small Moonraker proof of concept | Test position queries, motion and prepare/start endpoints before a full port. | Offered but not executed in the visible thread. |

Custom navigation links, theme configuration and iframe integration were suggested, not verified against a particular frontend release. Fluidd was an assistant-proposed alternative, not an operator requirement.

## 4. Proposed interface mapping

| OctoPrint responsibility | Proposed Klipper ecosystem equivalent |
|---|---|
| Queue motion through printer API | Moonraker HTTP POST to `/printer/gcode/script` or JSON-RPC `printer.gcode.script` |
| M114 response parsing | GET `/printer/objects/query?gcode_move` |
| Webcam snapshots for focus | Existing webcam snapshot endpoint, if configured |
| Power relay and camera service handoff | Host GPIO and restricted system helper |
| Capture progress and cancellation | Separate service API with polling or WebSocket updates |
| Capture tab and settings | Standalone frontend linked from Mainsail/Fluidd |

The historical proposal retained autofocus, plane fit, tile capture and preview concepts, replacing the host-specific integration layer rather than rewriting imaging algorithms.

### 4.1 Retrospective technical cautions

The historical position-query example was pseudocode and incorrectly assumed individual x/y/z fields directly under `result.gcode_move`. A Moonraker response uses `result.status.gcode_move` and position arrays; the intended coordinate frame must be chosen explicitly. The historical JSON-RPC method shorthand was also incomplete; `printer.gcode.script` is the full method name. These are retrospective engineering observations, not new API verification or hardware test results.

Motion submission must not be treated as physical motion completion. Preserve the completion-barrier rationale in DN-MFDIG-06. Marlin-specific commands such as M355 cannot be assumed to have equivalent native behavior under another firmware; illumination control must be explicitly mapped. Do not assume that a snapshot endpoint or camera-streamer exists merely because Moonraker is installed.

## 5. Disposition and retained rationale

- Do not revive a node-local Flask/FastAPI server, Mainsail/Fluidd fork, custom navigation integration, OctoPrint compatibility layer or background webcam service solely because it appeared in this proposal.
- Preserve separation of motion transport, capture orchestration, camera access and operator interface. A firmware change should not require rewriting the imaging pipeline.
- Treat Klipper, Marlin or another firmware as a separate motion-control trade study under current hardware and deployment constraints. This note neither selects nor disqualifies a firmware.
- No code changes, compatibility claims or new implementation tasks follow from this historical record.

## 6. Related documents

- [DN-MFDIG-05 — Historical Capture and Processing Design Trade Studies](DN-MFDIG-05.md)
- [DN-MFDIG-06 — Historical Capture Controls, Scan Geometry and Autofocus Decisions](DN-MFDIG-06.md)
- [CR-MFDIG-01 — Camera Stack & Capture Node Hardware Compatibility](CR-MFDIG-01.md)
- [Capture node](../capture-node/README.md)
- [Motion agent](../capture-node/agent/motion/README.md)
