from django.db.models import Count


def state_counts(model):
    rows = model.objects.values("state").annotate(total=Count("pk")).order_by("state")
    return {row["state"]: row["total"] for row in rows}


PAGE_SIZE = 25


def page_offset(request):
    from rest_framework.exceptions import ValidationError

    page = request.GET.get("page", "1")
    if not page.isascii() or not page.isdecimal() or len(page) > 5 or int(page) < 1:
        raise ValidationError("ページ番号が不正です")
    return (int(page) - 1) * PAGE_SIZE


def table_page(columns, records):
    from itertools import islice

    rows = [{key: row.get(key) for key in columns} for row in islice(records, PAGE_SIZE + 1)]
    return {"columns": columns, "rows": rows[:PAGE_SIZE], "more": len(rows) > PAGE_SIZE}


def model_page(request, table, sources):
    from django.http import Http404

    if table not in sources:
        raise Http404
    model, fields, ordering = sources[table]
    columns = fields.split()
    start = page_offset(request)
    records = model.objects.order_by(*ordering.split()).values(*columns)
    return table_page(columns, records[start : start + PAGE_SIZE + 1])
