"""Offline, single-image verification protocol. Outputs aggregate statistics only."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from iris import distance, extract_gray, read_gray, require


def load_rows(manifest):
    rows = []
    references = {}
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            record = tuple(
                (row.get(k) or "").strip()
                for k in ("subject", "eye", "session", "role", "file")
            )
            subject, eye, session, role, name = record
            require(
                all(record) and eye in ("left", "right") and role in ("ref", "probe"),
                "清单列或内容无效",
            )
            path = (manifest.parent / name).resolve()
            require(
                path.is_relative_to(manifest.parent.resolve()) and path.is_file(),
                "样本必须位于清单目录内",
            )
            if role == "ref":
                key = (subject, eye)
                require(key not in references, "每人每侧只允许一张参考图")
                references[key] = session
            rows.append((subject, eye, session, role, path))
    require(len({k[0] for k in references}) >= 2, "至少需要两名参与者")
    probes = set()
    for subject, eye, session, role, _ in rows:
        if role == "probe":
            key = subject, eye
            require(
                key in references and references[key] != session,
                "测试图必须有同侧跨次参考图",
            )
            probes.add(key)
    require(probes == set(references), "每个参考模板都必须有测试图")
    require(
        any(sum(k[1] == s for k in probes) >= 2 for s in ("left", "right")),
        "需要不同人员同侧眼样本",
    )
    return rows


def evaluate(manifest, threshold, engine="classic"):
    require(0 < threshold < 1, "需要预先指定 0 和 1 之间的实验阈值")
    rows = load_rows(manifest)
    if engine in ("ai", "fast"):
        from segment import Segmenter, extract_ai

        model = Segmenter(fast=engine == "fast")
    seen = set()
    refs = {}
    probes = []
    timings = []
    for subject, eye, _, role, path in rows:
        gray = read_gray(path)
        digest = hashlib.sha256(gray.tobytes()).digest()
        require(digest not in seen, "清单中有重复像素图像，已停止评测")
        seen.add(digest)
        start = perf_counter()
        try:
            code, _ = (
                extract_ai(gray, model)
                if engine in ("ai", "fast")
                else extract_gray(gray)
            )
        except ValueError:
            code = None
        timings.append((perf_counter() - start) * 1000)
        if role == "ref":
            refs[subject, eye] = code
        else:
            probes.append((subject, eye, code))

    groups = {
        k: {"attempts": 0, "scored": 0, "errors": 0} for k in ("genuine", "impostor")
    }
    for subject, eye, probe in probes:
        for (other, side), ref in refs.items():
            if side != eye:
                continue
            genuine = other == subject
            stats = groups["genuine" if genuine else "impostor"]
            stats["attempts"] += 1
            if probe is None or ref is None:
                continue
            try:
                score = distance(ref, probe)
            except ValueError:
                continue
            stats["scored"] += 1
            stats["errors"] += int((score <= threshold) != genuine)
    for key, stats in groups.items():
        stats["unscored"] = stats["attempts"] - stats["scored"]
        stats["fnmr" if key == "genuine" else "fmr"] = (
            stats["errors"] / stats["scored"] if stats["scored"] else None
        )
    return {
        "engine": engine,
        "threshold": threshold,
        "subjects": len({k[0] for k in refs}),
        "references": len(refs),
        "reference_failures": sum(c is None for c in refs.values()),
        "probes": len(probes),
        "probe_failures": sum(c is None for _, _, c in probes),
        "median_extraction_ms": round(float(np.median(timings)), 1),
        **groups,
        "unlock_allowed": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--threshold", type=float, required=True)
    parser.add_argument(
        "--engine", choices=("classic", "ai", "fast"), default="classic"
    )
    args = parser.parse_args()
    try:
        print(
            json.dumps(evaluate(args.manifest, args.threshold, args.engine), indent=2)
        )
    except (ValueError, OSError, ImportError) as exc:
        parser.error(str(exc) if type(exc) is ValueError else "检查数据集、模型和依赖")
