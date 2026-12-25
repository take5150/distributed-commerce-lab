"""Check existing API contracts against a Git revision before an independent release."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from google.protobuf.descriptor_pb2 import FileDescriptorSet
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def equal(old, new, location, errors):
    if old != new:
        errors.append(f"{location} の既存定義が変更または削除されました")


def openapi(old, new, path, errors):
    special = {"info", "paths", "components"}
    equal(
        {key: value for key, value in old.items() if key not in special},
        {key: value for key, value in new.items() if key not in special},
        path,
        errors,
    )
    for name, item in old["paths"].items():
        target = new["paths"].get(name, {})
        for key, value in item.items():
            equal(value, target.get(key), f"{path} {name} {key}", errors)
        for key in target.keys() - item.keys() - METHODS:
            errors.append(f"{path} {name} に既存操作へ影響し得る {key} が追加されました")
    for section, entries in old.get("components", {}).items():
        target = new.get("components", {}).get(section, {})
        for name, value in entries.items():
            equal(value, target.get(name), f"{path} components/{section}/{name}", errors)


def descriptors(root, paths):
    if not paths:
        return {}
    with TemporaryDirectory() as output:
        destination = Path(output) / "schema.pb"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "grpc_tools.protoc",
                "-Icontracts/proto",
                f"--descriptor_set_out={destination}",
                *paths,
            ],
            cwd=root,
            check=True,
        )
        files = FileDescriptorSet.FromString(destination.read_bytes())
    return {file.name: file for file in files.file}


def protobuf(old, new, errors):
    for name, file in old.items():
        current = new.get(name)
        if current is None:
            errors.append(f"{name} が削除されました")
            continue
        for key in ("package", "syntax", "edition", "options", "extension"):
            equal(getattr(file, key), getattr(current, key), f"{name} {key}", errors)
        for key in ("public_dependency", "weak_dependency"):
            previous = {file.dependency[i] for i in getattr(file, key)}
            updated = {current.dependency[i] for i in getattr(current, key)}
            equal(previous, updated, f"{name} {key}", errors)
        for key in ("message_type", "enum_type", "service"):
            by_name = {value.name: value for value in getattr(current, key)}
            for entry in getattr(file, key):
                updated = by_name.get(entry.name)
                location = f"{name} {entry.name}"
                if key != "service" or updated is None:
                    equal(entry, updated, location, errors)
                    continue
                equal(entry.options, updated.options, location, errors)
                methods = {method.name: method for method in updated.method}
                for method in entry.method:
                    equal(method, methods.get(method.name), f"{location}.{method.name}", errors)


def check(base):
    revision = (
        git("rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").decode().strip()
    )
    paths = git("ls-tree", "-r", "--name-only", revision, "--", "contracts").decode().splitlines()
    errors = []
    proto_paths = []
    with TemporaryDirectory() as directory:
        snapshot = Path(directory)
        for path in paths:
            if path.endswith(".proto") and path.startswith("contracts/proto/"):
                previous = snapshot / path
                previous.parent.mkdir(parents=True, exist_ok=True)
                previous.write_bytes(git("show", f"{revision}:{path}"))
                proto_paths.append(path)
                continue
            is_event = re.fullmatch(r"contracts/events/v[0-9]+\.json", path)
            if path != "contracts/openapi/public.json" and not is_event:
                continue
            if not (ROOT / path).is_file():
                errors.append(f"{path} が削除されました")
                continue
            old = json.loads(git("show", f"{revision}:{path}"))
            new = json.loads((ROOT / path).read_text())
            if is_event:
                equal(old, new, path, errors)
            else:
                openapi(old, new, path, errors)
        event_dir = ROOT / "contracts/events"
        for path in event_dir.glob("v*.json"):
            Draft202012Validator.check_schema(json.loads(path.read_text()))
        current_proto = sorted(
            str(path.relative_to(ROOT)) for path in (ROOT / "contracts/proto").rglob("*.proto")
        )
        protobuf(descriptors(snapshot, proto_paths), descriptors(ROOT, current_proto), errors)
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", help="比較元の Git リビジョン")
    errors = check(parser.parse_args().base)
    if errors:
        sys.exit("\n".join(errors))
    print("OpenAPI・protobuf・イベントの既存契約を確認しました")
