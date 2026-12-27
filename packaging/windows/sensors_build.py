"""Compile and embed a fixed set of verified, unmodified NuGet binaries."""

import hashlib
import json
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def build_sensors(app, cache, csc, icon):
    from flowscreen.sensors import COMMON

    with tempfile.TemporaryDirectory() as tmp:
        rules = Path(tmp) / "SensorRules.cs"
        names = sorted(
            group + "/" + kind + "/" + name
            for group, readings in COMMON.items()
            for kind, name in readings
        )
        rules.write_text(
            "using System; using System.Collections.Generic; static class SensorRules {"
            "internal static readonly HashSet<string> Keep = new HashSet<string>(StringComparer.OrdinalIgnoreCase){"
            + ",".join(json.dumps(name) for name in names)
            + "};}",
            encoding="utf8",
        )
        files = []
        notes = [
            "Unmodified dependencies. Source repositories and commit IDs below.",
            "MPL-2.0 except HidSharp (see below) and System.* (MIT).",
        ]
        for name, version, member, digest, source in json.loads(
            (HERE / "sensor-lock.json").read_text()
        ):
            filename = (name + "." + version + ".nupkg").lower()
            url = (
                "https://api.nuget.org/v3-flatcontainer/"
                + name.lower()
                + "/"
                + version
                + "/"
                + filename
            )
            package = cache / filename
            if not package.is_file():
                with urllib.request.urlopen(url, timeout=90) as r:
                    content = r.read()
                if hashlib.sha256(content).hexdigest() != digest:
                    raise ValueError(name)
                package.write_bytes(content)
            if hashlib.sha256(package.read_bytes()).hexdigest() != digest:
                raise ValueError("Unexpected package: " + name)
            dest = Path(tmp) / Path(member).name
            with ZipFile(package) as z:
                dest.write_bytes(z.read(member))
                notes.extend(
                    [
                        name + " " + version,
                        url,
                        source or z.read("LICENSE.txt").decode("utf-8-sig"),
                    ]
                )
            files.append(dest)
        for license_name in ("MPL", "MIT"):
            notes.append((HERE / ("sensor-" + license_name + ".txt")).read_text("utf8"))
        notice = app / "LICENSE-Sensors.txt"
        notice.write_text("\n\n".join(notes), encoding="utf8")
        worker = Path(tmp) / "FlowScreenSensors.exe"
        base = [
            str(csc),
            "/nologo",
            "/optimize+",
            "/platform:x64",
            "/target:winexe",
            "/codepage:65001",
            "/r:System.ServiceProcess.dll",
        ]
        subprocess.run(
            [
                *base,
                "/r:System.Web.Extensions.dll",
                "/r:" + str(Path(tmp) / "LibreHardwareMonitorLib.dll"),
                "/out:" + str(worker),
                str(HERE / "SensorService.cs"),
                str(rules),
            ],
            check=True,
        )
        subprocess.run(
            [
                *base,
                "/r:System.Windows.Forms.dll",
                "/win32icon:" + str(icon),
                *[
                    "/resource:" + str(f) + "," + f.name
                    for f in [worker, notice, *files]
                ],
                "/out:" + str(app / "FlowScreenSensorSetup.exe"),
                str(HERE / "SensorSetup.cs"),
            ],
            check=True,
        )
