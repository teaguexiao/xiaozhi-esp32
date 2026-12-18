"""Split the CAD print plate into registered STL meshes and group the 3MF face."""

from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
import trimesh

NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
ET.register_namespace("", NS)
Q = "{" + NS + "}"
MODEL = "3D/3dmodel.model"


def package(source):
    with ZipFile(source) as archive:
        data = {key: archive.read(key) for key in archive.namelist()}
    root = ET.fromstring(data[MODEL])
    resources, build = root.find(Q + "resources"), root.find(Q + "build")
    parts = {p.get("id"): p for p in resources.findall(Q + "object")}
    lid_id = str(max(map(int, parts)) + 1)
    lid = ET.SubElement(
        resources, Q + "object", id=lid_id, type="model", name="Reactor"
    )
    group = ET.SubElement(lid, Q + "components")
    meshes = {}
    for item in list(build):
        part = parts[item.get("objectid")]
        if part.get("pindex") == "2":
            part.set("name", "Coils")
        name = part.get("name")
        matrix = np.eye(4)
        if "transform" in item.attrib:
            matrix[:3] = np.fromstring(item.get("transform"), sep=" ").reshape(4, 3).T
        vertices = [[float(v.get(c)) for c in "xyz"] for v in part.iter(Q + "vertex")]
        faces = [
            [int(f.get(c)) for c in ("v1", "v2", "v3")]
            for f in part.iter(Q + "triangle")
        ]
        mesh = trimesh.Trimesh(vertices, faces).apply_transform(matrix)
        if name in ("Cover", "Coils", "Core", "Halo"):
            build.remove(item)
            ET.SubElement(group, Q + "component", item.attrib)
        meshes.setdefault(name, []).append(mesh)
    ET.SubElement(build, Q + "item", objectid=lid_id)
    # Shift the plate into positive XY without changing part registration.
    for item in build:
        transform = item.get("transform", "1 0 0 0 1 0 0 0 1 0 0 0").split()
        for i in (9, 10):
            transform[i] = str(float(transform[i]) + 32)
        item.set("transform", " ".join(transform))
    assert len(build) == 4 and len(group) == 13 and len(meshes) == 7
    Path("STL").mkdir(exist_ok=True)
    for name, pieces in meshes.items():
        mesh = trimesh.util.concatenate(pieces)
        # All face bodies share the same axis, including the ten sectors.
        mesh.apply_translation(
            [0, -62, 0]
            if name in ("Cover", "Coils", "Core", "Halo")
            else [-mesh.bounds.mean(axis=0)[0], -mesh.bounds.mean(axis=0)[1], 0]
        )
        mesh.vertices[np.abs(mesh.vertices) < 1e-6] = 0
        path = Path("STL") / (name + ".stl")
        mesh.export(path)
        check = trimesh.load_mesh(path)
        assert check.is_volume and abs(check.bounds[0, 2]) < 1e-5, name
        print(path, len(pieces), check.extents.round(3))
    data[MODEL] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with ZipFile("Arc-V3.3mf", "w", ZIP_DEFLATED) as archive:
        for name, payload in data.items():
            archive.writestr(name, payload)


if __name__ == "__main__":
    package(sys.argv[1])
