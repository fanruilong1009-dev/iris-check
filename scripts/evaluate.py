"""Offline, single-image verification protocol. Outputs aggregate statistics only."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from iris import combine_rounds, distance, extract_gray, read_gray, require


def load_rows(manifest, cancelled=lambda: False):
    rows = []
    references = {}
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if cancelled():
                raise InterruptedError()
            record = tuple(
                (row.get(k) or "").strip()
                for k in ("subject", "eye", "session", "role", "file")
            )
            subject, eye, session, role, name = record
            require(
                all(record) and eye in ("left", "right") and role in ("ref", "probe"),
                "清单列或内容无效",
            )
            require(
                not Path(name).anchor and ".." not in Path(name).parts,
                "仅允许清单目录内的相对路径",
            )
            path = (manifest.parent / name).resolve()
            require(
                path.is_relative_to(manifest.parent.resolve()) and path.is_file(),
                "样本必须位于清单目录内",
            )
            if role == "ref":
                key = (subject, eye)
                sessions = references.setdefault(key, set())
                require(session not in sessions, "同一人同侧参考图需要不同的采集会话")
                sessions.add(session)
            rows.append((subject, eye, session, role, path))
    require(len({k[0] for k in references}) >= 2, "至少需要两名参与者")
    counts = {len(ids) for ids in references.values()}
    require(counts in ({1}, {3}), "所有人每侧须统一使用一张或三张跨次参考图")
    probes = set()
    for subject, eye, session, role, _ in rows:
        if role == "probe":
            key = subject, eye
            require(
                key in references and session not in references[key],
                "测试图必须有同侧跨次参考图",
            )
            probes.add(key)
    require(probes == set(references), "每个参考模板都必须有测试图")
    require(
        any(sum(k[1] == s for k in probes) >= 2 for s in ("left", "right")),
        "需要不同人员同侧眼样本",
    )
    return rows


def demo_rows():
    """Procedural classic/AI input, always kept in memory."""
    import cv2
    from demo import eye, motion

    for seed in (7, 31, 42):
        base = eye(seed)
        for step in (0, 2, 4, 6, 8):
            frame = motion(base, step)
            yield (
                str(seed),
                "left",
                str(step),
                "ref" if step < 6 else "probe",
                cv2.cvtColor(frame[:, 210:750], cv2.COLOR_BGR2GRAY),
            )


def evaluate(manifest, threshold, engine="classic", *, cancelled=lambda: False):
    require(0 < threshold < 1, "需要预先指定 0 和 1 之间的实验阈值")
    require(engine in ("classic", "ai", "fast"), "评测模式无效")
    rows = load_rows(manifest, cancelled) if manifest is not None else demo_rows()
    if engine in ("ai", "fast"):
        from segment import Segmenter, extract_ai

        model = Segmenter(fast=engine == "fast")
    seen = set()
    groups_of_refs = {}
    probes = []
    timings = []
    for subject, eye, _, role, path in rows:
        if cancelled():
            raise InterruptedError()
        gray = read_gray(path) if manifest is not None else path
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
            groups_of_refs.setdefault((subject, eye), []).append(code)
        else:
            probes.append((subject, eye, code))

    refs = {}
    for key, codes in groups_of_refs.items():
        if cancelled():
            raise InterruptedError()
        combined = None
        if all(c is not None for c in codes):
            try:
                combined = codes[0] if len(codes) == 1 else combine_rounds(codes)[0]
            except ValueError:
                pass
        refs[key] = combined
    rounds = len(next(iter(groups_of_refs.values())))
    return {
        "source": "manifest" if manifest is not None else "synthetic",
        "engine": engine,
        "threshold": threshold,
        "subjects": len({k[0] for k in refs}),
        "references": len(refs),
        "reference_images_per_template": rounds,
        "reference_failures": sum(c is None for c in refs.values()),
        "probes": len(probes),
        "probe_failures": sum(c is None for _, _, c in probes),
        "median_extraction_ms": round(float(np.median(timings)), 1),
        **score_trials(refs, probes, threshold, cancelled),
        "unlock_allowed": False,
    }


def score_trials(refs, probes, threshold, cancelled=lambda: False):
    """Each probe is tried against all enrolled references of the same side."""
    groups = {
        k: {"attempts": 0, "scored": 0, "errors": 0, "not_enrolled": 0}
        for k in ("genuine", "impostor")
    }
    for subject, eye, probe in probes:
        for (other, side), ref in refs.items():
            if cancelled():
                raise InterruptedError()
            if side != eye:
                continue
            genuine = other == subject
            stats = groups["genuine" if genuine else "impostor"]
            stats["attempts"] += 1
            if ref is None:
                stats["not_enrolled"] += 1
                continue
            if probe is None:
                continue
            try:
                score = distance(ref, probe)
            except ValueError:
                continue
            stats["scored"] += 1
            stats["errors"] += int((score <= threshold) != genuine)
    for key, stats in groups.items():
        genuine = key == "genuine"
        stats["unscored"] = stats["attempts"] - stats["scored"]
        stats["fnmr" if genuine else "fmr"] = (
            stats["errors"] / stats["scored"] if stats["scored"] else None
        )
        # A missing reference is an enrollment failure. An unscorable probe
        # against an enrolled reference is rejected by this offline protocol.
        eligible = stats["attempts"] - stats["not_enrolled"]
        rejected_no_score = eligible - stats["scored"]
        failures = stats["errors"] + (rejected_no_score if genuine else 0)
        stats.update(
            eligible=eligible,
            rejected_no_score=rejected_no_score,
            trial_errors=failures,
        )
        stats["frr" if genuine else "far"] = failures / eligible if eligible else None
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("manifest", type=Path, nargs="?")
    source.add_argument("--demo", action="store_true")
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
