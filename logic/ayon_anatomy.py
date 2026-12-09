"""Where AYON publishes a product: the project's anatomy (roots + publish templates).

Used for Deadline's OutputDirectory0 of the publish jobs ("Explore Job Output" in the
Deadline Monitor). A best effort: the folder AYON will most likely write the version to,
None when it can't be worked out. No Qt, no ayon_api here.

    config  = project["config"]  ({"roots": {...}, "templates": {...}})
    template: core settings tools/publish/template_name_profiles pick the name
              ("default" when nothing matches), templates["publish"][name]["directory"]
"""
import re
import sys

from logic.product_names import _matches

_TOKEN = re.compile(r"\{([^{}]+)\}")


def platform_key():
    return "windows" if sys.platform.startswith("win") else ("darwin" if sys.platform == "darwin" else "linux")


def template_name_profiles(settings):
    """tools/publish/template_name_profiles of the core settings ([] when missing)."""
    try:
        profiles = settings["core"]["tools"]["publish"]["template_name_profiles"]
    except (KeyError, TypeError):
        return []
    return [p for p in profiles or [] if isinstance(p, dict)]


def template_name(profiles, product_type, task_name="", task_type="", host="traypublisher"):
    """The publish template name for the product (most specific profile; 'default')."""
    best = None
    for order, p in enumerate(profiles or []):
        checks = [_matches(p.get("product_types") or p.get("families"), product_type),
                  _matches(p.get("hosts"), host),
                  _matches(p.get("task_types"), task_type),
                  _matches(p.get("task_names"), task_name, regex=True)]
        if False in checks:
            continue
        score = (-sum(1 for c in checks if c), order)
        if best is None or score < best[0]:
            best = (score, p.get("template_name") or "default")
    return best[1] if best else "default"


def _templates(config):
    return (config or {}).get("templates") or {}


def _special(templates, name):
    """{@version} -> templates['version'] (also under templates['common'])."""
    for src in (templates, templates.get("common") or {}):
        if name in src and not isinstance(src[name], dict):
            return str(src[name])
    return None


def _expand_specials(text, templates, depth=0):
    if depth > 10:
        return text
    out = re.sub(r"\{@([^{}:]+)\}", lambda m: _special(templates, m.group(1)) or m.group(0), text)
    return out if out == text else _expand_specials(out, templates, depth + 1)


def _lookup(data, key):
    cur = data
    for part in key.replace("[", ".").replace("]", "").split("."):
        if not part:
            continue
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, dict) and part.lower() in cur:
            cur = cur[part.lower()]
        else:
            return None
    return cur


def _fill(text, data):
    """Fill {key[sub]:spec} tokens; None when a token has no value."""
    missing = []

    def one(m):
        token = m.group(1)
        key, _, spec = token.partition(":")
        val = _lookup(data, key.strip())
        if val is None or isinstance(val, dict):
            missing.append(key)
            return ""
        try:
            return format(val, spec) if spec else str(val)
        except (ValueError, TypeError):
            return str(val)
    out = _TOKEN.sub(one, text)
    return None if missing else out


def _optional(text, data):
    """AYON optional parts <...>: kept when all their keys have values."""
    def one(m):
        filled = _fill(m.group(1), data)
        return m.group(1) if filled is not None else ""
    return re.sub(r"<([^<>]*)>", one, text)


def format_template(template, data, templates=None):
    """The filled template; None when a needed value is missing."""
    text = _expand_specials(template or "", templates or {})
    # a format spec may itself hold a special: {version:0>{@version_padding}}
    text = _expand_specials(text, templates or {})
    text = _optional(text, data)
    return _fill(text, data)


def publish_directory(config, data, name="default"):
    """The publish directory for the data (see publish_data) - or None."""
    templates = _templates(config)
    publish = templates.get("publish") or {}
    tpl = (publish.get(name) or publish.get("default") or {})
    directory = tpl.get("directory") if isinstance(tpl, dict) else None
    if not directory:
        path = tpl.get("path") if isinstance(tpl, dict) else None
        directory = path.rsplit("/", 1)[0] if path and "/" in path else None
    if not directory:
        return None
    roots = {}
    for root_name, per_os in ((config or {}).get("roots") or {}).items():
        roots[root_name] = per_os.get(platform_key()) if isinstance(per_os, dict) else per_os
    out = format_template(directory, dict(data, root=roots), templates)
    if not out:
        return None
    out = re.sub(r"(?<!^)/{2,}", "/", out.replace("\\", "/"))
    return out.replace("/", "\\") if platform_key() == "windows" else out


def publish_data(project, project_code, folder_path, folder_type, task_name, task_type, product_type,
                 product_name, version, task_short=""):
    """Template data for one product version (AYON's keys)."""
    parts = [p for p in (folder_path or "").split("/") if p]
    try:
        version = int(version)
    except (TypeError, ValueError):
        pass
    return {"project": {"name": project, "code": project_code or project},
            "hierarchy": "/".join(parts[:-1]),
            "folder": {"name": parts[-1] if parts else "", "type": folder_type or ""},
            "asset": parts[-1] if parts else "",
            "task": {"name": task_name or "", "type": task_type or "", "short": task_short or task_name or ""},
            "product": {"type": product_type or "", "name": product_name or ""},
            "family": product_type or "", "subset": product_name or "",
            "version": version}
