from django.http import HttpResponse
from shared.events import aws
from shared.http import route, ValidationError, new_id
from . import repository

bucket = "lab-products"


@route("POST DELETE", "admin")
def upload(r, pk):
    doc = repository.get(pk)
    s3 = aws("s3")
    key = None
    if r.method == "POST":
        file = r.FILES["file"]
        if (
            file.content_type not in ("image/png", "image/jpeg", "image/webp")
            or file.size > 4000000
        ):
            raise ValidationError()
        key = new_id()
        s3.put_object(Bucket=bucket, Key=key, Body=file.read(), ContentType=file.content_type)
    row = repository.save({"image": key}, pk)
    if doc.get("image"):
        s3.delete_object(Bucket=bucket, Key=doc["image"])
    return row


def download(r, key):
    s3 = aws("s3")
    try:
        obj = s3.get_object(Bucket=bucket, Key=str(key))
    except s3.exceptions.NoSuchKey:
        return HttpResponse(status=404)
    return HttpResponse(obj["Body"].read(), content_type=obj["ContentType"])
