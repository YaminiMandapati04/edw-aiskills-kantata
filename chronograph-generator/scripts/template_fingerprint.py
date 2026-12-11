#!/usr/bin/env python3
"""Content fingerprint of the Chronograph template: what the build depends on, not the file's bytes.

    python template_fingerprint.py <template.xlsx> [--map assets/chronograph_map.json]

Why: an .xlsx is a zip package. Saving it through SharePoint, OneDrive or Excel rewrites metadata (author, dates,
document properties, SharePoint customXml and [trash] parts) and gives the file a new byte hash even when not one
cell changed. Pinning the byte hash refused such files although the template was the same.

What is fingerprinted (method "content-v1"), for every sheet in order:
- the sheet name;
- every non-empty cell: its address, data type, and value, with formulas as their text (so a changed formula, label,
  constant or a moved row changes the fingerprint);
- every cell's number format where it is not General (empty cells included);
- merged ranges, and comment text with its cell.
What is ignored: docProps (author, created and modified dates, custom properties), customXml, [trash] and other
package parts, zip ordering and compression, styles other than number formats (fonts, fills, borders, widths),
defined names and external links (the build removes these with sanitize() anyway, and check_workbook.py refuses an
output that still carries them).

With --map it compares against the map's template_fingerprint and exits 1 on a mismatch.
"""
import argparse
import datetime as dt
import hashlib
import json
import sys

METHOD = "content-v1"


def _value(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return ["bool", v]
    if isinstance(v, (int, float)):
        return ["num", repr(float(v))]
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return ["date", v.isoformat()]
    if isinstance(v, str):
        return ["str", v]
    text = getattr(v, "text", None)                 # ArrayFormula / DataTableFormula
    ref = getattr(v, "ref", None)
    return [type(v).__name__, str(text if text is not None else v), str(ref) if ref else None]


def canonical(path):
    """Yield the canonical records the fingerprint is computed over."""
    from openpyxl import load_workbook
    wb = load_workbook(path)                         # formulas as text, not cached values
    yield ["method", METHOD]
    yield ["sheets", list(wb.sheetnames)]
    for ws in wb.worksheets:
        yield ["sheet", ws.title]
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                fmt = c.number_format if c.number_format and c.number_format != "General" else None
                if v is None and fmt is None:
                    continue
                rec = ["cell", c.coordinate, c.data_type if v is not None else None, _value(v)]
                if fmt is not None:
                    rec.append(fmt)
                yield rec
                if c.comment is not None:
                    yield ["comment", c.coordinate, c.comment.text]
        yield ["merged", sorted(str(r) for r in ws.merged_cells.ranges)]


def fingerprint(path):
    h = hashlib.sha256()
    for rec in canonical(path):
        h.update(json.dumps(rec, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        h.update(b"\n")
    return f"{METHOD}:{h.hexdigest()}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("template")
    ap.add_argument("--map", help="compare with this map's template_fingerprint")
    a = ap.parse_args()
    fp = fingerprint(a.template)
    out = {"template": a.template, "fingerprint": fp}
    if a.map:
        with open(a.map, encoding="utf-8") as fh:
            pinned = json.load(fh).get("template_fingerprint")
        out["pinned"] = pinned
        out["match"] = fp == pinned
    print(json.dumps(out, indent=2))
    return 0 if out.get("match", True) else 1


if __name__ == "__main__":
    sys.exit(main())
