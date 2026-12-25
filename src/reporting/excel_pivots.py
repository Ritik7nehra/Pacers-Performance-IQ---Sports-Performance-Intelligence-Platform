"""Native Excel PivotTables, written with openpyxl's pivot classes.

openpyxl cannot calculate a pivot table. It writes the definition (which table,
which fields) and Excel builds the result when the workbook is opened.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from openpyxl.pivot.cache import CacheDefinition, CacheField, CacheSource, SharedItems, WorksheetSource
from openpyxl.pivot.fields import Text
from openpyxl.pivot.table import (
    DataField,
    FieldItem,
    Location,
    PivotField,
    PivotTableStyle,
    RowColField,
    TableDefinition,
)
from openpyxl.utils import get_column_letter


@dataclass(frozen=True)
class Pivot:
    name: str
    rows: str  # column headings of the source table
    columns: str
    value: str
    summary: str  # "count" or "average"
    value_label: str


def build_cache(table_name: str, frame: pd.DataFrame, axis_fields: set[str]) -> CacheDefinition:
    """One cache for all pivots. `frame` has the same columns, in the same order, as the Excel table."""
    fields = []
    for name in frame.columns:
        if name in axis_fields:
            items = [Text(v=str(value)) for value in sorted(frame[name].dropna().unique())]
            shared = SharedItems(_fields=items)
        else:
            shared = SharedItems()
        fields.append(CacheField(name=name, sharedItems=shared, numFmtId=0))
    return CacheDefinition(
        cacheSource=CacheSource(type="worksheet", worksheetSource=WorksheetSource(name=table_name)),
        cacheFields=fields,
        saveData=False,
        refreshOnLoad=True,
        createdVersion=6,
        refreshedVersion=6,
        minRefreshableVersion=3,
    )


def add_pivot(sheet, cache: CacheDefinition, pivot: Pivot, frame: pd.DataFrame, cache_id: int, top_row: int = 4) -> None:
    names = list(frame.columns)
    row_index, column_index, value_index = (names.index(n) for n in (pivot.rows, pivot.columns, pivot.value))
    row_count, column_count = frame[pivot.rows].nunique(), frame[pivot.columns].nunique()

    def field(index: int) -> PivotField:
        if index in (row_index, column_index):
            size = frame[names[index]].nunique()
            items = [FieldItem(x=position) for position in range(size)] + [FieldItem(t="default")]
            return PivotField(axis="axisRow" if index == row_index else "axisCol", items=items, showAll=False)
        return PivotField(dataField=index == value_index, showAll=False)

    # Two heading rows, one per row item, and a grand total; labels, one per column item, and a total.
    last_row = top_row + row_count + 2
    last_column = get_column_letter(column_count + 2)
    table = TableDefinition(
        name=pivot.name,
        cacheId=cache_id,
        dataCaption="Values",
        location=Location(ref=f"A{top_row}:{last_column}{last_row}", firstHeaderRow=1, firstDataRow=2, firstDataCol=1),
        pivotFields=[field(index) for index in range(len(names))],
        rowFields=[RowColField(x=row_index)],
        colFields=[RowColField(x=column_index)],
        dataFields=[DataField(name=pivot.value_label, fld=value_index, subtotal=pivot.summary,
                              numFmtId=1 if pivot.summary == "average" else 0, baseField=0, baseItem=0)],
        pivotTableStyleInfo=PivotTableStyle(name="PivotStyleMedium2", showRowHeaders=True, showColHeaders=True,
                                            showLastColumn=True),
        createdVersion=6,
        updatedVersion=6,
        minRefreshableVersion=3,
        useAutoFormatting=True,
        applyWidthHeightFormats=True,
        outline=True,
        outlineData=True,
        indent=0,
        itemPrintTitles=True,
    )
    table.cache = cache
    sheet.add_pivot(table)
