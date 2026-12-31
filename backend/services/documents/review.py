"""Present literal report rows and separate arithmetic from transcription."""

from .analysis import QUALIFIED, compare, displayed


def value_at(report, index, row, field):
    return report.get("corrections", {}).get(f"{index}.{field}", displayed(row.get(field)) or "")


def rows(report):
    pages = {page["number"]: page for page in report.get("pages", [])}
    for index, original in enumerate(report.get("findings", [])):
        data = {key: value_at(report, index, original, key)
                for key in ("test_name", "value", "unit", "reference_range", "report_flag")}
        page = (original.get("value") or original.get("test_name") or {}).get("page")
        source = pages.get(page, {})
        reviewed = bool(report.get("saved") or report.get("temporary") and report.get("reviewed"))
        range_ = data["reference_range"]
        comparison, _ = compare(
            data["value"], data["unit"], range_,
            ocr=source.get("method", "").endswith("_ocr") and not reviewed,
            qualified=bool(QUALIFIED.search(range_)),
        )
        if source.get("status", "complete") != "complete":
            comparison = "not_compared"
        yield {**data, "index": index, "page": page, "comparison": comparison,
               "panel": displayed(original.get("panel")), "method": displayed(original.get("method"))}


def matched_values(first, second):
    def index(report):
        output, repeated = {}, set()
        for row in rows(report):
            key = " ".join(row["test_name"].casefold().split())
            if not key or not row["value"] or not row["unit"]:
                continue
            if key in output:
                repeated.add(key)
            output[key] = {"name": row["test_name"], "value": row["value"], "unit": row["unit"],
                           "range": row["reference_range"], "page": row["page"]}
        return {key: value for key, value in output.items() if key not in repeated}

    left, right = index(first), index(second)
    return [{"first": row, "second": right[key], "same_unit": row["unit"].casefold() == right[key]["unit"].casefold()}
            for key, row in left.items() if key in right][:40]
