# Project brief: Pacers Performance IQ

## Executive objective

Build a portfolio system that demonstrates how a sports performance intelligence analyst can transform fragmented athlete data into timely, explainable, and trustworthy staff decisions.

## Primary stakeholders

- Director of Performance and Sports Science
- Strength and conditioning staff
- Athletic training and sports medicine staff
- Player development staff
- Basketball analytics and data engineering staff
- Coaches who need concise, contextual reporting

## Operational scenario

At the start of each day, performance staff need to review the previous session, current athlete self-report, testing results, recent exposure, movement screens, and upcoming competition. The current challenge is rarely a lack of data. It is the difficulty of integrating systems, judging whether changes are meaningful, and communicating the result without oversimplifying it.

## Product promise

The application provides one morning review workflow:

1. Identify athletes with deviations from their own baseline.
2. Show the components that created the signal.
3. Display whether the latest test is recent and reliable enough to interpret.
4. Connect the alert to workload and movement context.
5. Provide an action note framed as a staff conversation.
6. Preserve the underlying data and SQL query for deeper analysis.

## Key questions

- Is today's value meaningfully different from the athlete's recent pattern?
- Is the change larger than expected measurement noise?
- Is the signal isolated to one domain or present across multiple domains?
- How recent is the supporting test?
- Is pose confidence high enough to review the movement output?
- What additional context should staff check before changing the plan?
- Is a game-performance relationship stable across athletes and positions, or only descriptive noise?

## Success criteria

### Technical

- Reproducible pipeline from source CSV to analytical warehouse and dashboard
- Tests for core mathematical functions and key data constraints
- Indexed SQL tables and reusable views
- Clear separation of source facts, derived features, and presentation layer
- No dependency on proprietary athlete data

### Analytical

- Baselines exclude the current observation to prevent leakage
- Early observations are labeled as baseline building
- Test changes incorporate trial-level variability
- Missing or stale tests reduce confidence instead of silently appearing current
- Game-performance analysis includes a non-causality warning

### Communication

- A staff member can identify the lowest-scoring athlete and reason within ten seconds
- Every flag has a reason code and confidence level
- The project can be explained to both technical and sports-performance audiences
- Limitations are visible in the dashboard rather than hidden in documentation

## MVP and extensions

### Included MVP

- Synthetic data generator, with messy source exports
- Cleaning with a rejected-row log and a generated data-flow document
- Session load and wellness integration
- CMJ, sprint, COD, and strength testing
- Measurement-aware change detection
- MediaPipe movement-video script (not yet run on a video)
- SQLite warehouse and SQL views
- DuckDB and dbt models, data contracts and a SQL question library
- Alert-quality evaluation, statistics and forecast validation
- Excel, PDF and Power BI outputs; tests, CI and Docker
- Streamlit and static HTML dashboards
- R reliability script (not yet run)
- Automated checks

### Strong future extensions

- Hierarchical model separating athlete, position, and schedule effects
- Bayesian posterior intervals instead of categorical thresholds
- Force-time curve ingestion rather than summary metrics
- Multi-camera 3D reconstruction or validated OpenCap integration
- Practice-plan recommendation simulator with human approval
- Role-based access, audit logging, encrypted storage, and cloud deployment
- Scheduled data orchestration with Dagster or Airflow
- Scheduled, access-controlled delivery of the morning report to approved recipients
