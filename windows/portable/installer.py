"""Create an offline per-user x64 MSI from the verified portable ZIP (wixl 0.106)."""

import argparse
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

PRODUCT = "Iris Check 1.0 RC1"
CODE = "C2589C36-D5ED-4999-BB33-F84465D513B2"
UPGRADE = "256CE059-47DA-4560-95A3-650132BDB0EB"


def identifier(name):
    return uuid.uuid5(uuid.UUID(CODE), name.lower())


def create_spec(app):
    node = ET.SubElement
    root = ET.Element("Wix", xmlns="http://schemas.microsoft.com/wix/2006/wi")
    product = node(
        root,
        "Product",
        Id=CODE,
        Name=PRODUCT,
        Language="1033",
        Version="1.0.0",
        Manufacturer="Iris Check",
        UpgradeCode=UPGRADE,
    )
    node(
        product,
        "Package",
        InstallerVersion="500",
        Compressed="yes",
        InstallScope="perUser",
    )
    node(product, "Media", Id="1", Cabinet="IrisCheck.cab", EmbedCab="yes")
    target = node(product, "Directory", Id="TARGETDIR", Name="SourceDir")
    local = node(target, "Directory", Id="LocalAppDataFolder")
    programs = node(local, "Directory", Id="UserPrograms", Name="Programs")
    install = node(programs, "Directory", Id="INSTALLDIR", Name="IrisCheck-RC1")
    menu = node(target, "Directory", Id="ProgramMenuFolder")
    feature = node(product, "Feature", Id="Application", Title=PRODUCT, Level="1")

    def component(parent, rel):
        uid = identifier(rel)
        comp = node(
            parent, "Component", Id="C" + uid.hex, Guid=str(uid).upper(), Win64="yes"
        )
        node(feature, "ComponentRef", Id=comp.get("Id"))
        return comp

    def add(parent, directory):
        for file in sorted(directory.iterdir()):
            rel = file.relative_to(app).as_posix()
            key = identifier(rel).hex
            if file.is_dir():
                add(node(parent, "Directory", Id="D" + key, Name=file.name), file)
            else:
                node(
                    component(parent, rel),
                    "File",
                    Id="F" + key,
                    Name=file.name,
                    Source="IrisCheck/" + rel,
                    KeyPath="yes",
                )

    add(install, app)
    shortcut = component(menu, "start-menu")
    node(
        shortcut,
        "Shortcut",
        Id="AppShortcut",
        Name=PRODUCT,
        Target="[INSTALLDIR]IrisCheck.exe",
        WorkingDirectory="INSTALLDIR",
    )
    node(
        shortcut,
        "RegistryValue",
        Root="HKCU",
        Key=r"Software\IrisCheck\RC1",
        Name="Installed",
        Type="integer",
        Value="1",
        KeyPath="yes",
    )
    return ET.ElementTree(root)


def build(archive, output):
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp).resolve()
        app = staging / "IrisCheck"
        seen = set()
        with ZipFile(archive) as z:
            for name in z.namelist():
                path = PurePosixPath(name)
                if (
                    not name.startswith("IrisCheck/")
                    or ".." in path.parts
                    or "\\" in name
                    or ":" in name
                    or name.lower() in seen
                ):
                    raise ValueError("Unexpected archive path")
                seen.add(name.lower())
                z.extract(name, staging)
        # MSI's Western codepage cannot represent the Chinese ZIP filename.
        (app / "使用说明.txt").rename(app / "README-zh.txt")
        for f in (
            "IrisCheck.exe",
            "runtime/start.py",
            "models/iris.onnx",
            "scripts/desktop.py",
        ):
            if not (app / f).is_file():
                raise ValueError("Incomplete release")
        create_spec(app).write(
            staging / "setup.wxs", encoding="utf-8", xml_declaration=True
        )
        subprocess.run(
            ["wixl", "-a", "x64", "-o", "setup.msi", "setup.wxs"],
            cwd=staging,
            check=True,
        )
        (staging / "setup.msi").rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.archive.resolve(), args.output.resolve())
