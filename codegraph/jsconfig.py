"""Monorepo import resolution for TS/JS: `tsconfig` paths/`baseUrl` and package `exports`.

Read at index time from the repository root; the graph stores resolved edges, so
query tools never read these files. Unresolvable specifiers stay external, exactly
as before."""

from __future__ import annotations

import json
import os
import posixpath
from dataclasses import dataclass, field
from typing import Any

from .discover import SKIP_DIRS

MAX_CONFIG_FILES = 200
_CONDITIONS = ("types", "import", "require", "default")
_EXTENDS_DEPTH = 10


@dataclass
class TsConfig:
    """One `tsconfig.json`/`jsconfig.json`: `paths` targets are relative to `base_dir`."""

    dir: str  # repo-relative directory of the config file, "" for the repository root
    base_dir: str  # repo-relative directory `paths`/bare lookups resolve against
    paths: list[tuple[str, list[str]]] = field(default_factory=list)

    def covers(self, file_path: str) -> bool:
        return not self.dir or file_path == self.dir or file_path.startswith(self.dir + "/")


@dataclass
class PackageConfig:
    """One named `package.json` (a workspace package or the repository root)."""

    dir: str
    name: str
    exports: Any = None
    entry: str = ""  # types/module/main fallback for the "." subpath


@dataclass
class MonorepoConfig:
    tsconfigs: list[TsConfig] = field(default_factory=list)
    packages: list[PackageConfig] = field(default_factory=list)

    def resolve(self, file_path: str, spec: str) -> list[str]:
        """Repo-relative candidate paths (in lookup order) for a bare TS/JS specifier."""
        out: list[str] = []
        # Nearest tsconfig whose directory contains the importing file.
        for cfg in sorted(self.tsconfigs, key=lambda c: len(c.dir), reverse=True):
            if not cfg.covers(file_path):
                continue
            for target in _match_paths(cfg, spec):
                _append(out, cfg.base_dir, target)
            _append(out, cfg.base_dir, spec)  # bare specifier looked up under baseUrl
            break
        # Longest matching package name wins ("@scope/pkg" before "@scope").
        for pkg in sorted(self.packages, key=lambda p: len(p.name), reverse=True):
            if spec == pkg.name:
                subpath = "."
            elif spec.startswith(pkg.name + "/"):
                subpath = "." + spec[len(pkg.name) :]
            else:
                continue
            for target in _export_targets(pkg.exports, subpath):
                _append(out, pkg.dir, target)
            if not pkg.exports:
                if subpath == "." and pkg.entry:
                    _append(out, pkg.dir, pkg.entry)
                else:
                    _append(out, pkg.dir, subpath)
            break
        return out


def _append(out: list[str], base: str, rel: str) -> None:
    if not isinstance(rel, str) or not rel:
        return
    if rel.startswith("./"):
        rel = rel[2:]
    if not rel or rel.startswith("/") or rel.startswith(".."):
        return
    joined = posixpath.normpath(posixpath.join(base, rel)) if base else posixpath.normpath(rel)
    if joined.startswith("..") or joined.startswith("/") or joined == ".":
        return
    if joined not in out:
        out.append(joined)


def _match_paths(cfg: TsConfig, spec: str) -> list[str]:
    for pattern, targets in cfg.paths:
        if "*" in pattern:
            prefix, suffix = pattern.split("*", 1)
            if (
                spec.startswith(prefix)
                and spec.endswith(suffix)
                and len(spec) >= len(prefix) + len(suffix)
            ):
                star = (
                    spec[len(prefix) : len(spec) - len(suffix)] if suffix else spec[len(prefix) :]
                )
                return [t.replace("*", star) for t in targets if isinstance(t, str)]
        elif pattern == spec:
            return [t for t in targets if isinstance(t, str)]
    return []


def _condition_values(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            out.extend(_condition_values(item))
        return out
    if isinstance(value, dict):
        values: list[str] = []
        for cond in _CONDITIONS:
            if cond in value:
                values.extend(_condition_values(value[cond]))
        return values
    return []


def _export_targets(exports: Any, subpath: str) -> list[str]:
    """Targets for `subpath` ('.' or './x') from a package.json `exports` map."""
    if isinstance(exports, (str, list)):
        return _condition_values(exports) if subpath == "." else []
    if not isinstance(exports, dict):
        return []
    keys = list(exports)
    if keys and all(key.startswith(".") for key in keys):
        if subpath in exports:
            return _condition_values(exports[subpath])
        for pattern, value in sorted(exports.items(), key=lambda kv: len(kv[0]), reverse=True):
            if "*" not in pattern:
                continue
            prefix, suffix = pattern.split("*", 1)
            if subpath.startswith(prefix) and subpath.endswith(suffix):
                star = (
                    subpath[len(prefix) : len(subpath) - len(suffix)]
                    if suffix
                    else subpath[len(prefix) :]
                )
                return [t.replace("*", star) for t in _condition_values(value)]
        return []
    return _condition_values(exports) if subpath == "." else []


def _read_json(path: str) -> Any | None:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _merge_options(root: str, rel_path: str, seen: set[str]) -> tuple[dict[str, Any], str]:
    """(compilerOptions, base_dir) merged over the `extends` chain; child entries win.

    `baseUrl` is anchored to the config file that declared it; when a child inherits
    `baseUrl` it keeps the parent's directory, while a child-declared `baseUrl`
    resolves against the child's own directory."""
    rel_path = posixpath.normpath(rel_path)
    rel_dir = posixpath.dirname(rel_path)
    if rel_path in seen or len(seen) >= _EXTENDS_DEPTH:
        return {}, rel_dir
    seen.add(rel_path)
    data = _read_json(os.path.join(root, rel_path))
    if not isinstance(data, dict):
        return {}, rel_dir
    options: dict[str, Any] = {}
    base_dir = rel_dir
    extends = data.get("extends")
    if isinstance(extends, str) and extends.startswith("."):
        parent_rel = posixpath.normpath(posixpath.join(rel_dir, extends))
        parent, base_dir = _merge_options(root, parent_rel, seen)
        options.update(parent)
    child = data.get("compilerOptions")
    if isinstance(child, dict):
        options.update(child)
        base_url = child.get("baseUrl")
        if isinstance(base_url, str) and base_url and not base_url.startswith("/"):
            base_dir = posixpath.normpath(posixpath.join(rel_dir, base_url))
    if base_dir.startswith("..") or base_dir.startswith("/"):
        base_dir = rel_dir
    return options, base_dir


def load(root: str) -> MonorepoConfig:
    """Collect tsconfig/jsconfig and named package.json files from a repository."""
    config = MonorepoConfig()
    found = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")
        )
        if found >= MAX_CONFIG_FILES:
            break
        rel_dir = os.path.relpath(dirpath, root).replace(os.sep, "/")
        if rel_dir == ".":
            rel_dir = ""  # the repository root, so TsConfig.covers matches every file
        if "tsconfig.json" in filenames or "jsconfig.json" in filenames:
            found += 1
            _load_tsconfig(
                config,
                root,
                rel_dir,
                "tsconfig.json" if "tsconfig.json" in filenames else "jsconfig.json",
            )
        if "package.json" in filenames:
            found += 1
            _load_package(config, root, rel_dir)
    return config


def _load_tsconfig(config: MonorepoConfig, root: str, rel_dir: str, name: str) -> None:
    rel_path = posixpath.join(rel_dir, name) if rel_dir else name
    options, base_dir = _merge_options(root, rel_path, set())
    if not options:
        return
    paths = options.get("paths")
    entries: list[tuple[str, list[str]]] = []
    if isinstance(paths, dict):
        for pattern, targets in paths.items():
            if isinstance(pattern, str) and isinstance(targets, list):
                entries.append((pattern, targets))
    if entries or "baseUrl" in options:
        config.tsconfigs.append(TsConfig(dir=rel_dir, base_dir=base_dir, paths=entries))


def _load_package(config: MonorepoConfig, root: str, rel_dir: str) -> None:
    rel_path = posixpath.join(rel_dir, "package.json") if rel_dir else "package.json"
    data = _read_json(os.path.join(root, rel_path))
    if not isinstance(data, dict):
        return
    name = data.get("name")
    if not isinstance(name, str) or not name or name.startswith("."):
        return
    entry = ""
    for key in ("types", "module", "main"):
        value = data.get(key)
        if isinstance(value, str) and value:
            entry = value
            break
    config.packages.append(
        PackageConfig(dir=rel_dir, name=name, exports=data.get("exports"), entry=entry)
    )
