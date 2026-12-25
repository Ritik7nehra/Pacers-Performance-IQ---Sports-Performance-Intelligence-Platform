// One row per athlete per week, read from the DailyStatus table in the workbook.
// Needs no file path: paste it into the workbook the pipeline writes.
let
    Daily = Excel.CurrentWorkbook(){[Name = "DailyStatus"]}[Content],
    Typed = Table.TransformColumnTypes(Daily, {
        {"Date", type date}, {"Athlete ID", type text}, {"Position", type text}, {"Score", type number},
        {"Status", type text}, {"Sleep h", type number}, {"External load AU", type number}}),
    Weeks = Table.AddColumn(Typed, "Week starting", each Date.StartOfWeek([Date], Day.Monday), type date),
    Grouped = Table.Group(Weeks, {"Athlete ID", "Position", "Week starting"}, {
        {"Days", each Table.RowCount(_), Int64.Type},
        {"Flagged days", each List.Count(List.Select([Status], (s) => s = "Monitor" or s = "Discuss")), Int64.Type},
        {"Mean score", each List.Average([Score]), type nullable number},
        {"Total external load AU", each List.Sum([External load AU]), type nullable number},
        {"Mean sleep h", each List.Average([Sleep h]), type nullable number}}),
    // Merge (a lookup): put each athlete's season mean beside every week.
    Season = Table.Group(Typed, {"Athlete ID"}, {{"Season mean score", each List.Average([Score]), type nullable number}}),
    Merged = Table.NestedJoin(Grouped, {"Athlete ID"}, Season, {"Athlete ID"}, "season", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Merged, "season", {"Season mean score"}),
    Compared = Table.AddColumn(Expanded, "Score against season mean", each
        if [Mean score] = null or [Season mean score] = null then null else [Mean score] - [Season mean score],
        type nullable number),
    Sorted = Table.Sort(Compared, {{"Athlete ID", Order.Ascending}, {"Week starting", Order.Ascending}})
in
    Sorted
