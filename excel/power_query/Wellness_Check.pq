// Compare Wellness_Clean with data/clean/wellness.csv from the pipeline.
// The last two lines of the result should both be 0.
let
    Pipeline = Table.TransformColumnTypes(
        Table.PromoteHeaders(
            Csv.Document(File.Contents(DataFolder & "clean/wellness.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
            [PromoteAllScalars = true]),
        {
            {"date", type date}, {"athlete_id", type text}, {"sleep_hours", type number},
            {"sleep_quality_1_10", type number}, {"fatigue_1_10", type number}, {"soreness_1_10", type number},
            {"stress_1_10", type number}, {"mood_1_10", type number}, {"survey_complete", Int64.Type},
            {"source_system", type text}
        },
        "en-US"),
    Columns = Table.ColumnNames(Pipeline),
    // Each row as one line of text, blanks kept in place.
    AsText = (t as table) as list =>
        List.Transform(Table.ToRecords(Table.SelectColumns(t, Columns)), (r) =>
            Text.Combine(List.Transform(Record.FieldValues(r), (v) => if v = null then "" else Text.From(v, "en-US")), "|")),
    Mine = AsText(Wellness_Clean),
    Theirs = AsText(Pipeline),
    Result = #table({"check", "rows"}, {
        {"Rows from Power Query", List.Count(Mine)},
        {"Rows from the pipeline", List.Count(Theirs)},
        {"Only Power Query has", List.Count(List.Difference(Mine, Theirs))},
        {"Only the pipeline has", List.Count(List.Difference(Theirs, Mine))}
    })
in
    Result
