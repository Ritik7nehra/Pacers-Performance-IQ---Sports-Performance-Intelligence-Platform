# Power BI implementation guide

The CSV marts in `data/processed/` and `warehouse.sqlite` are ready for a Power BI version of the dashboard.

## Recommended model

Create a date dimension and use a star-style model:

- `DimDate[Date]` → `mart_daily_status[date]`
- `DimDate[Date]` → `mart_team_daily[date]`
- `DimDate[Date]` → `mart_test_change[date]`
- `DimDate[Date]` → `mart_movement_session[date]`
- `DimDate[Date]` → `mart_game_readiness[date]`
- `dim_athlete[athlete_id]` → every athlete-level fact or mart

Use one-to-many, single-direction relationships from dimensions to facts.

## Suggested pages

### 1. Morning board

- Date slicer
- Team mean readiness card
- Discuss and Monitor cards
- Wellness completion card
- Athlete status matrix with conditional formatting
- Primary-factor bar chart
- 60-day team trend

### 2. Athlete 360

- Athlete slicer
- Readiness trend
- Load 7-day and 28-day context
- Wellness components
- CMJ jump height and RSI-mod
- Recent test signals
- Recent movement screens

### 3. Testing lab

- Test and metric slicers
- Current vs baseline scatter
- Session CV distribution
- Change-signal table
- Position-group reliability table

### 4. Movement assessment

- Latest screening score by athlete
- Asymmetry vs trunk lean
- Pose confidence
- Athlete longitudinal trend
- Link or identifier for annotated video review

### 5. Performance bridge

- Readiness vs performance scatter
- Position and role filters
- Player-game table
- Descriptive association by status
- Prominent non-causality note

### 6. Data quality

- Dataset status
- Key nulls and duplicates
- Source freshness
- Data catalog

## Example DAX measures

```DAX
Team Mean Readiness =
AVERAGE ( mart_daily_status[readiness_score] )
```

```DAX
Discuss Athletes =
CALCULATE (
    DISTINCTCOUNT ( mart_daily_status[athlete_id] ),
    mart_daily_status[readiness_status] = "Discuss"
)
```

```DAX
Monitor Athletes =
CALCULATE (
    DISTINCTCOUNT ( mart_daily_status[athlete_id] ),
    mart_daily_status[readiness_status] = "Monitor"
)
```

```DAX
Wellness Completion % =
AVERAGE ( mart_daily_status[survey_complete] )
```

```DAX
Latest Available Date =
MAX ( mart_daily_status[date] )
```

```DAX
Latest Readiness Score =
VAR LatestDateForAthlete =
    CALCULATE (
        MAX ( mart_daily_status[date] ),
        ALLEXCEPT ( mart_daily_status, mart_daily_status[athlete_id] )
    )
RETURN
    CALCULATE (
        MAX ( mart_daily_status[readiness_score] ),
        mart_daily_status[date] = LatestDateForAthlete
    )
```

```DAX
Meaningful Test Changes =
CALCULATE (
    COUNTROWS ( mart_test_change ),
    mart_test_change[exceeds_demo_threshold] = 1
)
```

```DAX
Average Game Performance Index =
AVERAGE ( mart_game_readiness[performance_index_per36] )
```

## Conditional-formatting logic

- Discuss: dark red
- Monitor: amber
- Normal: green
- Building baseline or low confidence: neutral gray

Always display the text status and factor; do not rely on color alone.

## Delivery note

A `.pbix` file is not bundled because Power BI Desktop is a proprietary authoring environment. The project provides the model, marts, relationships, visual specification, and DAX required to build it quickly.
