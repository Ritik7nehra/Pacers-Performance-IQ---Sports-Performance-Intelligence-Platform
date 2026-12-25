# Interview and application story

## Project title for résumé

**Pacers Performance IQ — Basketball Athlete Monitoring and Movement Analytics Platform**

## One-line GitHub description

End-to-end sports performance intelligence platform integrating workload, wellness, athlete testing, markerless biomechanics, SQL, R, Python, and interactive dashboards using synthetic de-identified basketball data.

## Résumé bullets

- Engineered an end-to-end basketball performance intelligence platform in **Python and SQL**, integrating **21K+ synthetic source records** across session load, wellness, repeated athlete tests, movement screens, and player-game performance into an indexed SQLite warehouse and reusable analytical marts.
- Developed **individualized 28-day baseline monitoring** with robust z-scores, test-recency confidence, transparent reason codes, and measurement-aware CMJ change detection using trial CV, typical error, and smallest-worthwhile-change logic.
- Built a **MediaPipe/OpenCV markerless movement pipeline** that extracts lower-extremity joint-angle time series, trunk lean, inter-limb asymmetry, pose confidence, annotated video, and non-clinical screening summaries from standardized athlete footage.
- Delivered staff-facing analytics through an interactive **Streamlit dashboard**, standalone HTML report, Power BI-ready model, and SQL action-queue views; added automated data-quality checks and an **R reliability workflow** for ICC, SEM, and CV analysis.

## 30-second pitch

I wanted to build something closer to what a professional performance department actually needs than a standard shot-chart project. Pacers Performance IQ integrates load, wellness, repeated testing, movement video, and game context into a SQL warehouse. Python creates individualized baseline deviations and a morning staff queue, R evaluates measurement reliability, MediaPipe extracts movement features, and Streamlit communicates the result with confidence and limitations. The key design choice was to support staff judgment rather than pretend to predict injury.

## 90-second technical explanation

The demo creates a reproducible synthetic season for fifteen de-identified athletes. Source tables model daily session load, wellness, repeated CMJ/sprint/COD/strength testing, markerless movement trials, and player-game performance. I transform them into a SQLite warehouse with source facts, analytical marts, indexes, metadata, and operational views.

For daily monitoring, each athlete is compared with their own previous 28 observations using robust median/MAD z-scores, and the current value is excluded to prevent leakage. CMJ values expire after seven days, and the dashboard reports data confidence. The score is transparent: the staff can inspect exactly which component contributed most.

For testing, I retain all trials, calculate session CV, estimate recent typical error, and flag a change only when it exceeds measurement-aware noise. I also wrote an R script for ICC(2,1), SEM, typical error, and athlete-level reliability summaries.

For movement, an optional MediaPipe video pipeline exports frame-level knee and hip angles, trunk lean, knee-separation ratio, asymmetry, confidence, and an annotated clip. I clearly label it as screening only because camera setup and plane-specific validation matter.

Finally, I join same-day monitoring context to game performance for descriptive analysis. The dashboard explicitly avoids causal or medical claims and includes data-quality and governance views.

## Likely interview questions

### Why synthetic data?

Private athlete wellness, medical, testing, practice, and tracking data should not be fabricated as real or obtained without authorization. Synthetic data lets me demonstrate the engineering and analytical workflow honestly. Public game data can be added as a separate layer.

### Why not predict injury?

The operational question is usually whether a signal deserves review, not whether a model can produce a dramatic probability. Injury labels and exposures are difficult, and false confidence can be harmful. I focused on explainable deviation detection, measurement quality, and staff workflow.

### Why robust z-scores?

Athlete monitoring data can contain outliers and non-normal variation. Median/MAD scoring is less sensitive to a single extreme value. The baseline excludes the current observation and is individualized.

### Why include test reliability?

A changed number is not automatically a changed athlete. Repeated-trial CV, ICC, typical error, and recent variation help distinguish possible signal from measurement noise.

### What would you change with real data?

I would begin with stakeholder definitions, device-specific units, collection protocols, access rules, and data-quality profiling. I would validate every metric prospectively, tune alert burden, use role-based views, and avoid deploying a composite score until staff understood and trusted its components.

### How would you productionize it?

Move ingestion to scheduled orchestration, use a governed warehouse, add data contracts and tests, deploy behind team authentication, log access, encrypt sensitive data, create role-specific permissions, add monitoring, and use reviewed release processes.

## GitHub presentation checklist

- Pin the repository.
- Use the standalone dashboard as the first project image or link.
- Keep the synthetic-data disclaimer visible near the top.
- Add a two-minute screen recording: Morning board → Athlete 360 → Testing → Movement → SQL → Data quality.
- Include one architecture diagram and one data-model diagram.
- Do not use the official Pacers logo or imply endorsement.
