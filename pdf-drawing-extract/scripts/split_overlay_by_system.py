"""Split a registered source overlay into CAD imports by its system layers."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import time

import ezdxf
from ezdxf.addons import Importer
from ezdxf.math import Vec3


def witness(path):
    return {"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def canonical(value):
    if isinstance(value, Vec3):
        return tuple(value)
    if isinstance(value, (list, tuple)):
        return tuple(canonical(item) for item in value)
    return value


def signature(entity):
    attrs = {name: canonical(value) for name,value in entity.dxf.all_existing_dxf_attribs().items()
             if name not in {"handle", "owner"}}
    vertices = tuple(tuple(vertex) for vertex in entity.get_points()) if entity.dxftype()=="LWPOLYLINE" else ()
    return entity.dxftype(),attrs,vertices


def endpoints(entity):
    kind = entity.dxftype()
    if kind == "LWPOLYLINE":
        return [(point[0], point[1]) for point in entity.get_points()]
    if kind == "LINE":
        return [tuple(entity.dxf.start)[:2], tuple(entity.dxf.end)[:2]]
    return []


def split(source, output, ownership_path=None):
    clock = time.perf_counter()
    source = source.resolve()
    output.mkdir(parents=True, exist_ok=True)
    original = ezdxf.readfile(source)
    model = original.modelspace()
    ownership = json.loads(ownership_path.read_text(encoding="utf-8-sig")) if ownership_path else {}
    if ownership and ownership.get("source_sha256")!=witness(source)["sha256"]:
        raise ValueError("Ownership refers to another source revision")
    bindings = ownership.get("bindings",[])
    if len({row["source_handle"] for row in bindings})!=len(bindings):
        raise ValueError("Ambiguous ownership for source entity")
    owners = {row["source_handle"]:row["system_layer"] for row in bindings}
    for handle,layer in owners.items():
        if handle not in {entity.dxf.handle for entity in model} or layer not in original.layers:
            raise ValueError("Ownership entity or destination layer missing")
    effective_layer = lambda entity: owners.get(entity.dxf.handle,entity.dxf.layer)
    if original.header.get("$INSUNITS") != 4:
        raise ValueError("Registered overlay must explicitly use millimeters")
    inventory = Counter(effective_layer(entity) for entity in model)
    files = []
    names = set()
    for layer,count in sorted(inventory.items()):
        safe = re.sub(r"[^A-Za-z0-9_-]+", "-", layer).strip("-")
        name = f"CM01-OCR-{safe}-mm.dxf"
        if name.casefold() in names:
            raise ValueError("Two source layer names map to the same filename")
        names.add(name.casefold())
        entities = [entity for entity in model if effective_layer(entity) == layer]
        destination = ezdxf.new("R2010")
        destination.header["$INSUNITS"] = 4
        destination.header["$MEASUREMENT"] = 1
        destination.header["$INSBASE"] = (0,0,0)
        importer = Importer(original, destination)
        importer.import_entities(entities, destination.modelspace())
        importer.finalize()
        # Every entity remains present once. Explicit owner bindings only
        # change its destination layer, leaving its source geometry intact.
        for entity in destination.modelspace():
            entity.dxf.layer = layer
        if layer not in destination.layers:
            destination.layers.add(layer)
        source_layer = original.layers.get(layer)
        target_layer = destination.layers.get(layer)
        target_layer.dxf.color=source_layer.dxf.color
        target_layer.dxf.lineweight=source_layer.dxf.lineweight
        if source_layer.dxf.hasattr("true_color"):
            target_layer.dxf.true_color=source_layer.dxf.true_color
        path = output / name
        destination.saveas(path)
        reopened = ezdxf.readfile(path)
        if reopened.audit().has_errors:
            raise ValueError("DXF audit failed for " + layer)
        actual = list(reopened.modelspace())
        if len(actual) != count:
            raise ValueError("Entity count changed for " + layer)
        for old,new in zip(entities,actual):
            expected = old.copy()
            expected.dxf.layer = layer
            if signature(expected) != signature(new):
                raise ValueError("Entity geometry or attributes changed for " + layer + ":" + old.dxf.handle)
        a = original.layers.get(layer)
        b = reopened.layers.get(layer)
        if (a.dxf.color,a.dxf.get("true_color"),a.dxf.lineweight)!=(b.dxf.color,b.dxf.get("true_color"),b.dxf.lineweight):
            raise ValueError("System layer palette changed for " + layer)
        # Select a long source edge for the post-import XY test. A second
        # source vertex is selected from another entity when one is available.
        candidates = [(entity,endpoints(entity)) for entity in entities if len(endpoints(entity))>=2]
        if not candidates:
            raise ValueError("Layer has no source geometry to verify " + layer)
        edge,points = max(candidates,key=lambda item: Vec3(item[1][0]).distance(Vec3(item[1][-1])))
        samples = [{"source_handle":edge.dxf.handle,"host_xy_mm":points[0]},
                   {"source_handle":edge.dxf.handle,"host_xy_mm":points[-1]}]
        other = next(((entity,pts) for entity,pts in candidates if entity.dxf.handle!=edge.dxf.handle),None)
        if other:
            samples.append({"source_handle":other[0].dxf.handle,"host_xy_mm":other[1][0]})
        device_anchors=[]
        for binding in bindings:
            if binding["system_layer"]!=layer:
                continue
            entity=next(item for item in entities if item.dxf.handle==binding["source_handle"])
            pts=endpoints(entity)
            if pts:
                device_anchors.append({"device_id":binding.get("device_id"),"source_handle":entity.dxf.handle,"host_xy_mm":pts[0]})
        files.append({"system_layer":layer,"file":witness(path),"entity_count":count,
                      "entity_types":dict(Counter(entity.dxftype() for entity in entities)),
                      "rgb":list(a.rgb) if a.rgb else None,"anchors":samples,"device_anchors":device_anchors,
                      "source_to_split_handles":[{"source":old.dxf.handle,"split":new.dxf.handle} for old,new in zip(entities,actual)],
                      "attribute_and_vertex_parity":True,"audit_errors":0})
    if sum(item["entity_count"] for item in files)!=len(model):
        raise ValueError("Source coverage incomplete")
    result={"schema":"registered-overlay-system-split-v1","source":witness(source),
            "units":"mm","placement":"Origin; ThisViewOnly=true; preserved colors; no recentering",
            "system_count":len(files),"source_entity_count":len(model),"split_entity_count":sum(item["entity_count"] for item in files),
            "files":files,"groups":[{"name":"CHW pair","system_layers":["M-Chiller Supply","M-Chiller Return"]}],
            "ownership":witness(ownership_path) if ownership_path else None,"ownership_bindings":bindings,
            "common_layers":ownership.get("common_layers",{}),
            "elapsed_ms":round((time.perf_counter()-clock)*1000,3),"source_generator":witness(Path(__file__))}
    (output/"systems-manifest.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--output-dir",type=Path,required=True)
    parser.add_argument("--ownership",type=Path)
    args=parser.parse_args()
    result=split(args.source,args.output_dir,args.ownership)
    print(json.dumps({"system_count":result["system_count"],"entity_count":result["split_entity_count"],"output":str(args.output_dir.resolve()),"elapsed_ms":result["elapsed_ms"]},ensure_ascii=True))


if __name__=="__main__":
    main()
