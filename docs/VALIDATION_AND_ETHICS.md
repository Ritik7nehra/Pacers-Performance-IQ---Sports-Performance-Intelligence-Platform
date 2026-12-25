# Validation, interpretation, privacy, and ethics

## Why the project avoids injury prediction

Injury labels are sparse, definitions vary, athlete exposure changes, and false certainty can create harmful decisions. A portfolio model that announces injury probabilities from public or synthetic data would be less credible than a system that carefully detects deviations, reports uncertainty, and leaves decisions with qualified staff.

This project therefore uses the language **Normal / Monitor / Discuss** and never **safe / unsafe**, **cleared / not cleared**, or **injury likely**.

## What has been checked so far (synthetic data only)

| Item | Status |
|---|---|
| Keys, required fields, ranges and cross-table references | Automated on every run |
| Baselines exclude the current and future observations | Automated test |
| Alert burden and false positives against known disruptions | Measured; see the Alert quality page |
| Sensitivity to factors, test age and combination method | Measured; see `reports/alert_quality/` |
| Within-session CV and ICC | Measured |
| Within- against between-athlete effects | Measured |
| Sensitivity to baseline window and weights | Not yet done |
| Expert review of false positives, day-to-day reliability, movement validation | Needs real data and people |

## Analytical validation plan

### Data pipeline

- Primary-key and duplicate checks
- Required-field completeness
- Date and unit validation
- Source-to-mart row reconciliation
- Freshness check for each source
- Synthetic-data classification test

### Readiness features

- Confirm that rolling baselines exclude the current observation
- Compare median/MAD scoring with mean/standard-deviation scoring
- Run sensitivity analysis across baseline windows and weights
- Evaluate alert stability and alert burden
- Review false-positive examples with domain experts
- Preserve factor-level values so every status can be audited

### Athlete testing

- Standardize warm-up, instructions, trial count, rest, device, and time of day
- Estimate within-session CV and ICC before interpreting longitudinal change
- Compare observed change with typical error and smallest worthwhile change
- Retain trial data rather than storing only the best attempt
- Validate side-specific metrics separately
- Treat asymmetry cautiously when reliability is weaker than primary performance variables

### Movement assessment

- Lock camera distance, height, plane, lighting, floor markers, and frame rate
- Require the full athlete to remain visible
- Review annotated overlays and reject low-confidence frames
- Assess inter-session and inter-rater reliability
- Compare outputs with a trusted marker-based or validated markerless reference
- Validate each movement and plane separately
- Never generalize sagittal-plane accuracy to frontal or transverse measures

### Game-performance bridge

- Use time-aware train/test splits for predictive experiments
- Include player role, minutes, opponent, schedule density, home/away, and score state where available
- Separate within-player and between-player effects
- Report uncertainty and out-of-sample error
- Avoid causal wording unless the design supports causal identification

## Design implications from research and official documentation

### MediaPipe

Official MediaPipe Pose Landmarker documentation describes image, video, and live-stream modes and outputs landmarks in image coordinates and 3D world coordinates.

Project implication: the optional script uses video mode, timestamps every frame, exports raw frame features and
retains a confidence field. It has not yet been run on a video.

### Markerless validation

Turner, Chaaban, and Padua (2024) compared smartphone-based OpenCap with marker-based motion capture during return-to-sport tasks. Agreement was strongest for sagittal-plane knee and hip kinematics and lower for frontal and transverse planes.

Project implication: the dashboard states that markerless outputs are screening features, preserves the camera plane, and requires validation rather than treating all joint measures as equally accurate.

### CMJ reliability

Cabarkapa and colleagues (2025), studying baseball and track athletes and non-athletes, reported good-to-excellent reliability for many CMJ force-time metrics, while some landing and asymmetry measures were less reliable.

Project implication: trial CV and reliability are first-class outputs; a change is not automatically treated as meaningful, and asymmetry is presented cautiously.

### Basketball load monitoring

A systematic review of 122 basketball studies (Russell and colleagues, 2021) found internal load, external load or
both being measured, with inconsistent methods and terminology, and concluded that definitive statements about the
physical demands of the sport could not yet be made.

Project implication: the demo retains raw components, supports position filters, uses individualized baselines and
does not present one universal load threshold as truth.

## Privacy and access controls for a real deployment

A production implementation should include:

- Minimum necessary data collection
- Written purpose and retention policy
- Athlete notice and appropriate consent/authorization processes
- Role-based access by performance, medical, coaching, and analytics function
- Encryption in transit and at rest
- Audit logs for access and changes
- Secure secrets and vendor credential management
- Separation of medical records from coaching views where required
- Small-cell and export controls
- Incident response and data-deletion procedures
- Legal, collective bargaining, league, team, and organizational review

## References

- Google AI Edge. *Pose landmark detection guide for Python.* MediaPipe documentation.
- Turner JA, Chaaban CR, Padua DA. Validation of OpenCap: a low-cost markerless motion capture system for
  lower-extremity kinematics during return-to-sport tasks. *Journal of Biomechanics.* 2024;171:112200.
  https://doi.org/10.1016/j.jbiomech.2024.112200
- Cabarkapa D, et al. Reliability of vertical jump force-time metrics in collegiate athletes compared to
  recreationally active individuals. *Life.* 2025;15(12):1830. https://doi.org/10.3390/life15121830
- Russell JL, McLean BD, Impellizzeri FM, Strack DS, Coutts AJ. Measuring physical demands in basketball: an
  explorative systematic review of practices. *Sports Medicine.* 2021;51(1):81-112.
  https://doi.org/10.1007/s40279-020-01375-9
