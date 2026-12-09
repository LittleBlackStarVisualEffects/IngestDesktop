"""Variant out of an AYON product name, using the project's product name templates.

AYON builds product names from the "Product name profiles" in the core settings
(ayon+settings://core/tools/creator/product_name_profiles), e.g.
    {productType}{Variant}          render + Main          -> renderMain
    {productType}{Task}{Variant}    render + lgt + Utils   -> renderLgtUtils
So "renderLgtUtils" is variant "Utils", not "LgtUtils". variant_from_name() reads
a name back with the templates that apply to the product type and task.
No Qt, no ayon_api here.
"""
import re

DEFAULT_TEMPLATE = "{productType}{Variant}"
_TOKEN = re.compile(r"\{([^{}]+)\}")


def profiles_from_settings(settings):
    """The product name profiles from AYON project settings; None when they are not there."""
    try:
        creator = settings["core"]["tools"]["creator"]
    except (KeyError, TypeError):
        return None
    if not isinstance(creator, dict):
        return None
    profiles = creator.get("product_name_profiles")
    if profiles is None:
        profiles = creator.get("subset_name_profiles")  # older settings
    if profiles is None:
        return None
    out = []
    for p in profiles or []:
        if not isinstance(p, dict) or not p.get("template"):
            continue
        out.append({
            "product_types": list(p.get("product_types") or p.get("families") or []),
            "hosts": list(p.get("hosts") or []),
            "task_types": list(p.get("task_types") or []),
            "task_names": list(p.get("task_names") or p.get("tasks") or []),
            "template": str(p["template"]),
        })
    return out


def _matches(values, value, regex=False):
    """None = filter is empty (matches anything); True / False otherwise."""
    if not values:
        return None
    value = (value or "").lower()
    for v in values:
        v = str(v)
        if v.lower() == value:
            return True
        if regex:
            try:
                if re.fullmatch(v, value, re.IGNORECASE):
                    return True
            except re.error:
                pass
    return False


def templates_for(profiles, product_type, task_name="", task_type="", host=None):
    """Templates that may have built this product, most specific first (default last).

    The host is ignored when unknown: a product may come from any DCC.
    """
    scored = []
    for order, p in enumerate(profiles or []):
        checks = [_matches(p["product_types"], product_type),
                  _matches(p["task_types"], task_type),
                  _matches(p["task_names"], task_name, regex=True)]
        if host is not None:
            checks.append(_matches(p["hosts"], host))
        if False in checks:
            continue
        scored.append((-sum(1 for c in checks if c), order, p["template"]))
    out = []
    for _, _, tpl in sorted(scored):
        if tpl not in out:
            out.append(tpl)
    if DEFAULT_TEMPLATE not in out:
        out.append(DEFAULT_TEMPLATE)
    return out


def _cased(token_base, value):
    """{TASK} upper, {Task} first letter upper, {task} as it is (as AYON formats them)."""
    if len(token_base) > 1 and token_base.isupper():
        return value.upper()
    if token_base[:1].isupper():
        return value[:1].upper() + value[1:]
    return value


def template_regex(template, product_type, task_name="", task_type=""):
    """Regex for names built by the template; group 'variant' = the variant (None without one)."""
    parts, pos, has_variant = [], 0, False
    for m in _TOKEN.finditer(template):
        parts.append(re.escape(template[pos:m.start()]))
        pos = m.end()
        tok = m.group(1).strip()
        key = tok.replace("[", ".").replace("]", "")
        base = key.split(".")[0]
        low = key.lower()
        if low in ("producttype", "product.type", "family"):
            parts.append(re.escape(_cased(base, product_type)) if product_type else ".+?")
        elif low in ("task", "task.name"):
            parts.append(re.escape(_cased(base, task_name)) if task_name else ".+?")
        elif low == "task.type":
            parts.append(re.escape(_cased(base, task_type)) if task_type else ".+?")
        elif low == "variant":
            parts.append(".+" if has_variant else "(?P<variant>.+)")
            has_variant = True
        else:
            parts.append(".*?")
    parts.append(re.escape(template[pos:]))
    if not has_variant:
        return None
    return re.compile("".join(parts), re.IGNORECASE)


def variant_from_name(name, product_type, task_name="", task_type="", profiles=None, host=None):
    """The variant of a product name.

    profiles: from profiles_from_settings(); None = settings unknown, then a task
    name right after the product type is taken off too ("renderLgtUtils" -> "Utils").
    """
    name, product_type = name or "", product_type or ""
    task_name, task_type = task_name or "", task_type or ""
    for tpl in templates_for(profiles, product_type, task_name, task_type, host):
        rx = template_regex(tpl, product_type, task_name, task_type)
        m = rx.fullmatch(name) if rx else None
        if m and m.group("variant"):
            if tpl == DEFAULT_TEMPLATE and profiles is None:
                break  # settings unknown: also try taking the task off below
            return m.group("variant")
    rest = name[len(product_type):] if product_type and name.lower().startswith(product_type.lower()) else name
    if profiles is None and task_name and rest.lower().startswith(task_name.lower()) \
            and len(rest) > len(task_name):
        rest = rest[len(task_name):]
    return rest or name


def format_template(template, product_type, variant, task_name="", task_type=""):
    """The product name the template makes (as AYON formats it); None when the template
    needs a value that is not known here (e.g. {task[short]})."""
    values = {"producttype": product_type, "product.type": product_type, "family": product_type,
              "task": task_name, "task.name": task_name, "task.type": task_type,
              "variant": variant}
    out, pos = [], 0
    for m in _TOKEN.finditer(template):
        out.append(template[pos:m.start()])
        pos = m.end()
        tok = m.group(1).strip()
        key = tok.replace("[", ".").replace("]", "")
        val = values.get(key.lower())
        if val is None:
            return None
        out.append(_cased(key.split(".")[0], val))
    out.append(template[pos:])
    return "".join(out)


def expected_names(product_type, variant, task_name="", task_type="", profiles=None, host="traypublisher"):
    """Product names AYON may have given a published product, most likely first:
    from the project's templates for this host, product type and task (then the default)."""
    out = []
    for tpl in templates_for(profiles, product_type, task_name, task_type, host):
        name = format_template(tpl, product_type or "", variant or "", task_name or "", task_type or "")
        if name and name not in out:
            out.append(name)
    return out
