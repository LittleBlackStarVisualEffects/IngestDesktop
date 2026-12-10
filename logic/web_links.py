"""Web links to AYON / ftrack entities, for "Reveal in ..." (opened in the default browser;
whether the user is logged in there is not checked). No Qt.

AYON (as ayon-frontend's entityLinks.ts builds them):
    <server>/projects/<project>/overview?project=<p>&type=folder|task&id=<id>
    <server>/projects/<project>/products?project=<p>&type=folder|product|version&id=<id>
ftrack: the entity's ftrack id (attrib.ftrackId, set by the ftrack sync) as the page's
    entity and in its side panel (without entityId / itemId ftrack shows a 404 page):
    <server>/#entityId=<id>&entityType=task&slideEntityId=<id>&slideEntityType=task&itemId=projects&view=tasks
"""
from urllib.parse import quote, urlencode

AYON_PAGES = ("overview", "products")


def ayon_url(server, project, page, entity_type="", entity_id=""):
    """The AYON web page of the project, with the entity selected when given."""
    if not server or not project or page not in AYON_PAGES:
        return None
    url = f"{server.rstrip('/')}/projects/{quote(project, safe='')}/{page}"
    if entity_type and entity_id:
        url += "?" + urlencode({"project": project, "type": entity_type, "id": entity_id})
    return url


def ftrack_id(entity):
    """The ftrack id of an AYON entity dict (attrib.ftrackId, or data.ftrackId)."""
    for src in ((entity or {}).get("attrib") or {}, (entity or {}).get("data") or {}, entity or {}):
        if isinstance(src, dict) and src.get("ftrackId"):
            return str(src["ftrackId"])
    return ""


def ftrack_url(server, entity_id, entity_type="task"):
    """ftrack's web page with the entity open in its side panel. Shots, sequences, folders
    and tasks are all TypedContext - ftrack opens them as slideEntityType=task."""
    if not server or not entity_id:
        return None
    e_id, e_type = quote(entity_id, safe=""), quote(entity_type, safe="")
    return (f"{server.rstrip('/')}/#entityId={e_id}&entityType={e_type}"
            f"&slideEntityId={e_id}&slideEntityType={e_type}&itemId=projects&view=tasks")
