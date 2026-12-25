// Clean the raw wellness export with the same rules as src/quality/cleaning.py.
// Needs the DataFolder parameter. Wellness_Check compares the result with the pipeline's.
let
    SeasonStart = #date(2025, 10, 1),
    SeasonEnd = #date(2026, 4, 15),
    Months = {"jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"},
    Columns = {"date", "athlete_id", "sleep_hours", "sleep_quality_1_10", "fatigue_1_10", "soreness_1_10",
               "stress_1_10", "mood_1_10", "survey_complete", "source_system"},

    // Every column is read as text, so nothing is guessed at load time.
    ReadCsv = (name as text) as table =>
        Table.PromoteHeaders(
            Csv.Document(File.Contents(DataFolder & name), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
            [PromoteAllScalars = true]),

    // " p-9 " and "P09" are the same athlete.
    AthleteId = (raw as text) as nullable text =>
        let
            t = Text.Upper(Text.Trim(raw)),
            digits = if Text.StartsWith(t, "P-") then Text.Middle(t, 2) else Text.Middle(t, 1),
            ok = Text.StartsWith(t, "P") and Text.Length(digits) >= 1 and Text.Length(digits) <= 2
                and Text.Select(digits, {"0".."9"}) = digits
        in
            if ok then "P" & Text.PadStart(Text.From(Number.FromText(digits)), 2, "0") else null,

    // Three documented layouts: 2025-10-31, 10/31/2025 and 31-Oct-2025.
    ParseDate = (raw as text) as nullable date =>
        let
            t = Text.Trim(raw),
            slash = Text.Split(t, "/"),
            dash = Text.Split(t, "-"),
            parsed =
                if List.Count(slash) = 3 then
                    #date(Number.FromText(slash{2}), Number.FromText(slash{0}), Number.FromText(slash{1}))
                else if List.Count(dash) <> 3 then null
                else if Text.Length(dash{0}) = 4 then
                    #date(Number.FromText(dash{0}), Number.FromText(dash{1}), Number.FromText(dash{2}))
                else
                    #date(Number.FromText(dash{2}), List.PositionOf(Months, Text.Lower(dash{1})) + 1, Number.FromText(dash{0}))
        in
            try parsed otherwise null,

    // "7,26" is a decimal comma. Anything else must already be a plain number.
    ParseNumber = (raw as text) as nullable number =>
        let
            t = Text.Trim(raw),
            parts = Text.Split(t, ","),
            cleaned =
                if Text.Contains(t, "%") then "not a number"
                else if List.Count(parts) = 1 then t
                else if List.Count(parts) = 2 and Text.Length(parts{1}) <= 2 then parts{0} & "." & parts{1}
                else "not a number",
            value = try Number.FromText(cleaned, "en-US") otherwise null
        in
            if t = "" then null else value,

    // An unreadable or impossible value is blanked and the row is marked, so a good copy wins.
    Judge = (raw as text, v as nullable number, low as number, high as number) as record =>
        let
            okay = if Text.Trim(raw) = "" then true else if v = null then false else v >= low and v <= high
        in
            [Value = if okay then v else null, Bad = not okay],
    Rating = (raw as text) as record => Judge(raw, ParseNumber(raw), 1, 10),
    // 120 to 960 can only be minutes written where hours belong.
    SleepHours = (raw as text) as record =>
        let
            v = ParseNumber(raw),
            hours = if v <> null and v >= 120 and v <= 960 then Number.Round(v / 60, 2) else v
        in
            Judge(raw, hours, 0, 16),

    Roster = List.Transform(Table.Column(ReadCsv("raw/athletes.csv"), "athlete_id"), AthleteId),
    Numbered = Table.AddIndexColumn(ReadCsv("raw/wellness.csv"), "line", 2, 1, Int64.Type),
    Parsed = Table.AddColumn(Numbered, "p", (r) => [
        id = AthleteId(r[athlete_id]),
        day = ParseDate(r[date]),
        sleep = SleepHours(r[sleep_hours]),
        quality = Rating(r[sleep_quality_1_10]),
        fatigue = Rating(r[fatigue_1_10]),
        soreness = Rating(r[soreness_1_10]),
        stress = Rating(r[stress_1_10]),
        mood = Rating(r[mood_1_10]),
        complete = ParseNumber(r[survey_complete])
    ]),

    // Rows that cannot be tied to a real athlete and a day in the season are dropped.
    Tied = Table.SelectRows(Parsed, (r) =>
        r[p][id] <> null and List.Contains(Roster, r[p][id])
        and r[p][day] <> null and r[p][day] >= SeasonStart and r[p][day] <= SeasonEnd
        and (r[p][complete] = 0 or r[p][complete] = 1)),

    Rows = Table.FromRecords(List.Transform(Table.ToRecords(Tied), (r) => [
        date = r[p][day],
        athlete_id = r[p][id],
        sleep_hours = r[p][sleep][Value],
        sleep_quality_1_10 = r[p][quality][Value],
        fatigue_1_10 = r[p][fatigue][Value],
        soreness_1_10 = r[p][soreness][Value],
        stress_1_10 = r[p][stress][Value],
        mood_1_10 = r[p][mood][Value],
        // A survey without its main answers is not complete.
        survey_complete =
            if r[p][complete] = 1 and (r[p][sleep][Value] = null or r[p][fatigue][Value] = null
                or r[p][soreness][Value] = null) then 0 else r[p][complete],
        source_system = r[source_system],
        bad = if r[p][sleep][Bad] or r[p][quality][Bad] or r[p][fatigue][Bad] or r[p][soreness][Bad]
                or r[p][stress][Bad] or r[p][mood][Bad] then 1 else 0,
        submitted_at = r[submitted_at],
        line = r[line]
    ])),

    // One row per athlete and day: a good copy first, then the latest submission.
    Latest = Table.Group(Rows, {"athlete_id", "date"}, {{"keep", (g) => Table.First(Table.Sort(g, {
        {"bad", Order.Ascending}, {"submitted_at", Order.Descending}, {"line", Order.Descending}})), type record}}),
    Expanded = Table.ExpandRecordColumn(Latest, "keep", List.Difference(Columns, {"athlete_id", "date"})),
    Sorted = Table.Sort(Expanded, {{"athlete_id", Order.Ascending}, {"date", Order.Ascending}}),
    Typed = Table.TransformColumnTypes(Table.SelectColumns(Sorted, Columns), {
        {"date", type date}, {"athlete_id", type text}, {"sleep_hours", type number},
        {"sleep_quality_1_10", type number}, {"fatigue_1_10", type number}, {"soreness_1_10", type number},
        {"stress_1_10", type number}, {"mood_1_10", type number}, {"survey_complete", Int64.Type},
        {"source_system", type text}})
in
    Typed
