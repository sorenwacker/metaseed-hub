"""Dataset editor, tree, overview, validation, graph, and export routes."""

import logging
from typing import Annotated, Any

from fastapi import File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from metaseed import SkippedNode

from metaseed_hub.auth import TokenUser
from metaseed_hub.features import feature_of_action, granted
from metaseed_hub.models import (
    Dataset,
    Tenant,
)
from metaseed_hub.ui.dependencies import (
    CurrentUser,
    DbSession,
    get_dataset_for_editor,
    get_dataset_for_user,
)
from metaseed_hub.ui.helpers import (
    add_entities_in_order,
    ensure_dataset_facade,
    ensure_dataset_facade_for_write,
    get_tree_data_from_nodes,
    group_entities_by_type,
    parse_workbook_sheets,
    read_upload_capped,
    save_dataset_state,
)
from metaseed_hub.ui.helpers.load_report import skipped_node_message
from metaseed_hub.ui.helpers.spec_hash import dataset_profile_spec, spec_drift_message
from metaseed_hub.ui.helpers.text import safe_filename
from metaseed_hub.ui.helpers.validation_report import validation_issues
from metaseed_hub.ui.render import render_template
from metaseed_hub.ui.routes.seek import spec_supports_seek
from metaseed_hub.ui.security import csrf_error_response, validate_csrf_or_error
from metaseed_hub.ui.services.seek_connection import connection_for_user

from ._router import router

logger = logging.getLogger("metaseed_hub")


async def _build_dataset_context(
    dataset: Dataset,
    session: Any,
) -> dict[str, Any]:
    """Build common context for dataset views.

    Args:
        dataset: Dataset model.
        session: Database session for loading spec drafts.

    Returns:
        Dictionary with state, tree_data, and entity_descriptions.
    """
    state = await ensure_dataset_facade(dataset, session)
    tree_data = get_tree_data_from_nodes(state)

    # Get descriptions for entity types
    entity_descriptions: dict[str, str] = {}

    try:
        facade = state.get_or_create_facade()
        for entity_name in facade.entities:
            helper = getattr(facade, entity_name, None)
            if helper:
                entity_descriptions[entity_name] = helper.description or ""

    except Exception as e:
        # Log but don't crash
        logger.warning(f"Failed to load facade for dataset {dataset.id}: {e}")

    return {
        "state": state,
        "tree_data": tree_data,
        "entity_descriptions": entity_descriptions,
    }


def _script_safe_json(document: str) -> str:
    """Escape a JSON document for embedding inside a ``<script>`` element.

    An HTML parser ends a script block at the first ``</script``, whatever the
    JSON quoting around it, so dataset text containing one would close the
    block and have the rest of the title parsed as markup. The escapes are
    valid JSON, so a harvester reads the same document either way; the
    negotiated responses are served as RDF, not HTML, and need none of this.
    """
    return document.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


async def _publish_context(
    session: DbSession, dataset: Any, user: TokenUser, state: Any
) -> dict[str, Any] | None:
    """What the Publish dialog offers, or None for anyone but an owner."""
    from metaseed import MetaseedClient
    from metaseed.dcat.export import build_card

    from metaseed_hub.sharing import Role, resource_for, role_of
    from metaseed_hub.ui.dependencies import ensure_tenant_and_user
    from metaseed_hub.ui.routes.releases import publish_dialog_context

    _tenant, db_user = await ensure_tenant_and_user(session, user)
    if await role_of(session, resource_for("dataset"), dataset.id, db_user.id) is not Role.OWNER:
        return None
    try:
        card = build_card(MetaseedClient.from_facade(state.get_or_create_facade()))
    except Exception:  # a card failure must not take the page down
        logger.exception("DCAT card for %s failed", dataset.id)
        card = None
    return await publish_dialog_context(
        session,
        dataset,
        db_user.id,
        db_user.display_name or user.name or "",
        card.license if card is not None else None,
    )


def _dcat_documents(state: Any, identifier: str) -> dict[str, str] | None:
    """The dataset's DCAT card as {"dcat.jsonld": ..., "dcat.ttl": ...}.

    Harvesters read metadata from the landing page (embedded JSON-LD,
    content negotiation), never from a downloadable file — so the page and
    the negotiated representations serve the same card the export writes.
    None when the dataset derives no card (no entities).
    """
    from metaseed import MetaseedClient
    from metaseed.dcat.export import to_dcat

    client = MetaseedClient.from_facade(state.get_or_create_facade())
    try:
        return to_dcat(client, identifier=identifier) or None
    except Exception:  # a card failure must not take the page down
        logger.exception("DCAT card for %s failed", identifier)
        return None


@router.get("/{dataset_id}", response_class=HTMLResponse)
async def dataset_editor(
    request: Request,
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Dataset editor - wraps metaseed UI with hub chrome.

    Also the dataset's DCAT surface: ``Accept: application/ld+json`` or
    ``text/turtle`` answers the catalog record itself, the HTML page embeds
    the same record as JSON-LD, and every response carries a
    ``rel="describedby"`` Link — the three signals FAIR harvesters read.
    """
    # Verify user has access to this dataset
    dataset = await get_dataset_for_user(dataset_id, session, user)

    # Load tenant for breadcrumb
    tenant = await session.get(Tenant, dataset.tenant_id)

    # Build common dataset context
    try:
        ctx = await _build_dataset_context(dataset, session)
        root_types = ctx["state"].get_root_entity_types()
        dcat_documents = _dcat_documents(ctx["state"], dataset.name)

        # Content negotiation: a harvester asking for RDF gets the record
        # itself, not an HTML page it cannot read.
        accept = request.headers.get("accept", "")
        describedby = f'<{request.url.path}>; rel="describedby"; type="application/ld+json"'
        if dcat_documents and "application/ld+json" in accept:
            return Response(
                content=dcat_documents["dcat.jsonld"],
                media_type="application/ld+json",
                headers={"Link": describedby},
            )
        if dcat_documents and "text/turtle" in accept:
            return Response(
                content=dcat_documents["dcat.ttl"],
                media_type="text/turtle",
                headers={"Link": describedby},
            )
    except Exception as e:
        # Profile doesn't exist or is invalid - show error page
        logger.warning(f"Failed to load dataset {dataset_id}: {e}")
        return render_template(
            request=request,
            name="dataset.html",
            context={
                "user": user,
                "dataset": dataset,
                "tenant": tenant,
                "state": None,
                "root_types": [],
                "tree_data": [],
                "entity_descriptions": {},
                "nav_active": "home",
                "error": (
                    f"Could not load profile '{dataset.profile}' v{dataset.version}. "
                    "The profile may not exist or may be invalid."
                ),
            },
        )

    response = render_template(
        request=request,
        name="dataset.html",
        context={
            "user": user,
            "dataset": dataset,
            "tenant": tenant,
            "publish": await _publish_context(session, dataset, user, ctx["state"]),
            "state": ctx["state"],
            "root_types": root_types,
            "tree_data": ctx["tree_data"],
            "overview": entity_overview(ctx["tree_data"]),
            "entity_descriptions": ctx["entity_descriptions"],
            "seek_supported": "seek" in granted(request)
            and spec_supports_seek(await dataset_profile_spec(session, dataset)),
            "connection": await connection_for_user(session, user),
            "export_options": _adapter_export_options(dataset.profile, granted(request)),
            # Offered only while the dataset is empty: the importer replaces the
            # whole tree, so it is a way to start, not a way to merge.
            "import_option": (
                _source_import_option(dataset.profile, granted(request))
                if not ctx["tree_data"]
                else None
            ),
            "nav_active": "home",
            "dcat_jsonld": (
                _script_safe_json(dcat_documents["dcat.jsonld"]) if dcat_documents else None
            ),
        },
    )
    response.headers["Link"] = describedby
    return response


@router.get("/{dataset_id}/tree", response_class=HTMLResponse)
async def dataset_tree(
    request: Request,
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Return entity tree for a dataset."""
    # Verify user has access to this dataset
    dataset = await get_dataset_for_user(dataset_id, session, user)

    state = await ensure_dataset_facade(dataset, session)
    tree_data = get_tree_data_from_nodes(state)

    return render_template(
        request=request,
        name="partials/entity_tree.html",
        context={
            "tree_data": tree_data,
            "dataset_id": dataset_id,
        },
    )


@router.get("/{dataset_id}/root-buttons", response_class=HTMLResponse)
async def dataset_root_buttons(
    request: Request,
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Return root entity type buttons for the sidebar."""
    dataset = await get_dataset_for_user(dataset_id, session, user)

    state = await ensure_dataset_facade(dataset, session)
    root_types = state.get_root_entity_types()
    tree_data = get_tree_data_from_nodes(state)
    existing_root_types = [item["entity_type"] for item in tree_data]

    return render_template(
        request=request,
        name="partials/root_buttons.html",
        context={
            "dataset_id": dataset_id,
            "root_types": root_types,
            "existing_root_types": existing_root_types,
        },
    )


#: How many children of one entity the overview lists before a "Show more" row.
OVERVIEW_BATCH = 50

#: The overview opens with entities down to this depth listed (roots are 0).
OVERVIEW_OPEN_DEPTH = 1


def entity_overview(tree_data: list[dict[str, Any]]) -> dict[str, Any]:
    """Flatten the entity tree for the overview the center pane opens on.

    The rows are every entity in tree order, each knowing its parent and its
    place among its siblings, so the page can fold a level and batch a long
    list without asking again. ``hidden`` and ``expanded`` are the state on
    arrival: entities down to ``OVERVIEW_OPEN_DEPTH`` are listed, and at most
    ``OVERVIEW_BATCH`` children of any one entity.

    Args:
        tree_data: Nested tree as ``get_tree_data_from_nodes`` builds it.

    Returns:
        ``counts``: ``[(entity_type, n), ...]`` in order of first appearance,
        over the whole dataset; ``rows``: ``entity`` rows in tree order, with a
        ``more`` row closing each list longer than one batch.
    """
    counts: dict[str, int] = {}
    rows: list[dict[str, Any]] = []

    def walk(items: list[dict[str, Any]], depth: int, parent: str, shown: bool) -> None:
        for index, item in enumerate(items):
            entity_type = item.get("entity_type") or "Entity"
            counts[entity_type] = counts.get(entity_type, 0) + 1
            children = item.get("children") or []
            visible = shown and index < OVERVIEW_BATCH
            expanded = bool(children) and depth < OVERVIEW_OPEN_DEPTH
            rows.append(
                {
                    "kind": "entity",
                    "id": item.get("id"),
                    "label": item.get("label") or "Unnamed",
                    "entity_type": entity_type,
                    "depth": depth,
                    "parent": parent,
                    "index": index,
                    "child_count": len(children),
                    "expanded": expanded,
                    "hidden": not visible,
                }
            )
            walk(children, depth + 1, str(item.get("id") or ""), visible and expanded)
        if len(items) > OVERVIEW_BATCH:
            rows.append(
                {
                    "kind": "more",
                    "parent": parent,
                    "depth": depth,
                    "remaining": len(items) - OVERVIEW_BATCH,
                    "hidden": not shown,
                }
            )

    walk(tree_data, 0, "", True)
    return {"counts": list(counts.items()), "rows": rows, "batch": OVERVIEW_BATCH}


@router.get("/{dataset_id}/overview", response_class=HTMLResponse)
async def dataset_overview(
    request: Request,
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Return the overview panel with version history, comments, and sharing."""
    dataset = await get_dataset_for_user(dataset_id, session, user)

    # Check if there's any tree data
    state = await ensure_dataset_facade(dataset, session)
    tree_data = get_tree_data_from_nodes(state)

    return render_template(
        request=request,
        name="partials/dataset_overview.html",
        context={
            "dataset": dataset,
            "tree_data": tree_data,
            "overview": entity_overview(tree_data),
        },
    )


@router.post("/{dataset_id}/validate", response_class=HTMLResponse)
async def dataset_validate(
    request: Request,
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
) -> HTMLResponse:
    """Validate all entities in the dataset against their schemas."""
    try:
        validate_csrf_or_error(request)
    except Exception:
        return csrf_error_response()

    # Verify user has access to this dataset
    dataset = await get_dataset_for_user(dataset_id, session, user)

    # Collected during the load: a stored node that did not load is missing from
    # everything below, including the counts, so the panel has to say so itself.
    skipped: list[SkippedNode] = []
    state = await ensure_dataset_facade(dataset, session, on_skip=skipped.append)

    errors = _issues_by_entity(state, await validation_issues(state))
    drift = await spec_drift_message(session, dataset)
    return HTMLResponse(
        _render_validation_results(
            dataset_id,
            state,
            errors,
            drift=drift,
            unloadable=[skipped_node_message(skip) for skip in skipped],
        )
    )


def _issues_by_entity(state: Any, issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group the validator's issues per entity, in the shape the panel renders.

    An issue that names no node the tree holds -- a finding about the dataset
    as a whole, or about a node that did not load -- is listed under the
    dataset itself rather than dropped.
    """
    grouped: dict[str, dict[str, Any]] = {}
    for issue in issues:
        node = state.nodes_by_id.get(issue["entity_id"]) if issue["entity_id"] else None
        key = node.id if node else ""
        record = grouped.setdefault(
            key,
            {
                "node_id": key,
                "entity_type": node.entity_type if node else "Dataset",
                "label": node.label if node else "",
                "errors": [],
            },
        )
        record["errors"].append({"field": issue["field"] or "", "message": issue["message"]})
    return list(grouped.values())


def _entity_link(dataset_id: str, err: dict[str, Any]) -> str:
    """The link that opens the failing entity, or its bare label when there is no node."""
    import html as html_module

    label = html_module.escape(err["label"] or "")
    if not err["node_id"]:
        return f'<span class="entity-link">{label}</span>'
    return (
        '<a href="#" class="entity-link"'
        f' hx-get="/hub/datasets/{dataset_id}/entity/{err["node_id"]}"'
        f' hx-target="#editor" hx-swap="innerHTML">{label}</a>'
    )


def _render_validation_results(
    dataset_id: str,
    state: Any,
    errors: list[dict[str, Any]],
    drift: str | None = None,
    unloadable: list[str] | None = None,
) -> str:
    """Render the validation summary, per-type breakdown, and error list as HTML.

    Args:
        dataset_id: The dataset being reported on, for the entity links.
        state: The loaded AppState, for the per-type counts.
        errors: One record per entity that failed validation.
        drift: A message saying the specification changed since the dataset was
            written, or None. Shown above the summary because it usually
            explains the issues below it, but kept out of the counts: it is
            provenance, not an entity that failed.
        unloadable: One message per stored node that did not load. Shown first
            and kept out of the counts, which can only count what loaded --
            that is exactly why these need saying separately.

    Returns:
        The panel's HTML.
    """
    import html as html_module

    # Count entities by type
    entity_counts: dict[str, int] = {}
    for node in state.nodes_by_id.values():
        entity_counts[node.entity_type] = entity_counts.get(node.entity_type, 0) + 1

    total = len(state.nodes_by_id)
    # A record with no node is a finding about the dataset, not a failing entity.
    failing = sum(1 for e in errors if e["node_id"])
    valid_count = total - failing

    html = '<div class="validation-results">'

    if unloadable:
        html += '<div class="validation-unloadable"><strong>Entities that did not load</strong>'
        for message in unloadable:
            html += f"<p>{html_module.escape(message)}</p>"
        html += "</div>"

    if drift:
        html += (
            '<div class="validation-drift">'
            "<strong>Specification drift</strong>"
            f"<p>{html_module.escape(drift)}</p>"
            "</div>"
        )

    # Summary section
    if not errors:
        html += f"""
        <div class="validation-summary validation-success">
            <div class="validation-icon">&#10003;</div>
            <div class="validation-summary-text">
                <strong>All {total} entities are valid</strong>
                <p>Your dataset passes all validation checks.</p>
            </div>
        </div>
        """
    else:
        html += f"""
        <div class="validation-summary validation-error">
            <div class="validation-icon">&#10007;</div>
            <div class="validation-summary-text">
                <strong>{failing} of {total} entities have issues</strong>
                <p>{valid_count} valid. Fix issues below.</p>
            </div>
        </div>
        """

    # Entity type breakdown
    html += '<div class="validation-breakdown"><h4>Entity Summary</h4><div class="breakdown-grid">'
    for entity_type, count in sorted(entity_counts.items()):
        error_count = sum(1 for e in errors if e["entity_type"] == entity_type)
        status_class = "valid" if error_count == 0 else "invalid"
        html += f"""
        <div class="breakdown-item {status_class}">
            <span class="breakdown-type">{html_module.escape(entity_type)}</span>
            <span class="breakdown-count">{count - error_count}/{count} valid</span>
        </div>
        """
    html += "</div></div>"

    # Detailed errors
    if errors:
        html += '<div class="validation-errors"><h4>Issues to Fix</h4>'
        for err in errors:
            html += f"""
            <div class="validation-error-item">
                <div class="validation-entity">
                    <span class="entity-type-badge">{html_module.escape(err["entity_type"])}</span>
                    {_entity_link(dataset_id, err)}
                </div>
                <ul class="validation-error-list">
            """
            for field_err in err["errors"]:
                field = field_err["field"] or "(general)"
                html += (
                    f"<li><code>{html_module.escape(field)}</code>: "
                    f"{html_module.escape(field_err['message'])}</li>"
                )
            html += "</ul></div>"
        html += "</div>"

    html += "</div>"
    return html


@router.get("/{dataset_id}/graph", response_class=HTMLResponse)
async def dataset_graph(
    request: Request,
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
    node_id: str | None = None,
) -> Response:
    """Graph visualization of dataset entities.

    Args:
        node_id: Optional. If provided, only show this entity and its descendants.
    """
    # Verify user has access to this dataset
    dataset = await get_dataset_for_user(dataset_id, session, user)

    return render_template(
        request=request,
        name="graph.html",
        context={
            "user": user,
            "dataset": dataset,
            "node_id": node_id,
            "nav_active": "home",
        },
    )


def _filter_graph_to_subtree(graph_data: dict[str, Any], node_id: str) -> dict[str, Any]:
    """Restrict graph data to ``node_id`` in context: its ancestors and what it contains.

    Only *containment* edges are followed. A reference edge (dashed, e.g.
    ``Sample.study_ref``) points at something that is not a child, and following
    it walked back up to the study and down into every other branch, so focusing
    an entity returned the whole graph.

    The ancestors are kept as well as the descendants, because a leaf has no
    descendants: focusing one — an ENA ``SampleAttribute``, labelled with its
    ``tag`` — otherwise drew a single node with no edge at all. An entity is
    only meaningful next to what it hangs from.

    Levels are re-based so the shallowest kept node sits at 0. vis.js lays out
    hierarchically by level, and a view rooted at a level-2 node was drawn
    hanging below two empty ranks.

    An unknown ``node_id`` returns the graph unchanged, so a stale link renders
    the whole graph rather than an empty canvas.

    Args:
        graph_data: ``build_graph`` output with ``nodes`` and ``edges`` lists.
        node_id: The entity to focus.

    Returns:
        Graph data with nodes and edges outside the focused view removed.
    """
    if node_id not in {n["id"] for n in graph_data["nodes"]}:
        return graph_data

    # Containment only: a reference edge is drawn, never walked.
    children: dict[str, list[str]] = {}
    parents: dict[str, list[str]] = {}
    for edge in graph_data["edges"]:
        if edge.get("dashes"):
            continue
        children.setdefault(edge["from"], []).append(edge["to"])
        parents.setdefault(edge["to"], []).append(edge["from"])

    def reachable(via: dict[str, list[str]]) -> set[str]:
        seen = {node_id}
        queue = [node_id]
        while queue:
            for nxt in via.get(queue.pop(), []):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return seen

    keep = reachable(children) | reachable(parents)

    nodes = [n for n in graph_data["nodes"] if n["id"] in keep]
    shallowest = min((n.get("level", 0) for n in nodes), default=0)
    return {
        **graph_data,
        "nodes": [{**n, "level": n.get("level", 0) - shallowest} for n in nodes],
        "edges": [e for e in graph_data["edges"] if e["from"] in keep and e["to"] in keep],
    }


@router.get("/{dataset_id}/api/graph")
async def dataset_graph_api(
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
    node_id: str | None = None,
) -> Response:
    """Return graph data for visualization (JSON API).

    Builds nodes and edges from the facade via the hub's graph service.

    Args:
        node_id: Optional. If provided, only include this node and its descendants.
    """
    from fastapi.responses import JSONResponse

    from metaseed_hub.ui.services.graph import build_graph

    # Verify user has access to this dataset
    dataset = await get_dataset_for_user(dataset_id, session, user)

    state = await ensure_dataset_facade(dataset, session)

    graph_data = build_graph(state.get_or_create_facade())
    if node_id:
        graph_data = _filter_graph_to_subtree(graph_data, node_id)

    return JSONResponse(content=graph_data)


@router.get("/{dataset_id}/export")
async def dataset_export(
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Export dataset data to Excel file.

    Uses the hub's export service to generate an Excel workbook containing all
    entities in the dataset.
    """
    from fastapi.responses import StreamingResponse

    from metaseed_hub.ui.services.export import export_to_bytes, generate_filename

    dataset = await get_dataset_for_user(dataset_id, session, user)
    state = await ensure_dataset_facade(dataset, session)
    facade = state.get_or_create_facade()

    excel_bytes = export_to_bytes(facade)
    filename = generate_filename(facade)

    # If no data, use dataset name for filename
    if not filename or filename == "export.xlsx":
        filename = f"{safe_filename(dataset.name, fallback='dataset')}.xlsx"

    return StreamingResponse(
        excel_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{dataset_id}/export/yaml")
async def dataset_export_yaml(
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Download the dataset as a YAML file the New Dataset import reads back."""
    from metaseed_hub.ui.services.export import export_to_yaml, generate_filename

    dataset = await get_dataset_for_user(dataset_id, session, user)
    state = await ensure_dataset_facade(dataset, session)
    facade = state.get_or_create_facade()

    filename = generate_filename(facade, "yaml")
    return Response(
        export_to_yaml(facade),
        media_type="application/yaml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _not_granted(feature: str | None) -> str:
    """What to tell a person who has not switched a feature on."""
    return (
        f"The {feature or 'requested'} integration is off; "
        "switch it on under Integrations on your profile page."
    )


def _source_import_option(profile: str, features: set[str]) -> dict[str, str] | None:
    """The import control a profile offers, from metaseed's registry, or None.

    None as well when the person's groups do not grant the importer's feature.

    Carries the action's own wording for the single value it takes, since an
    accession and a BrAPI server URL are not interchangeable and the hub should
    not hold a per-repository phrasebook.
    """
    from metaseed_hub.ui.services.repository_import import source_import_action

    action = source_import_action(profile)
    if action is None or feature_of_action(action.key) not in features:
        return None
    return {
        "label": action.label,
        "input_label": action.input_label,
        "placeholder": action.input_placeholder,
    }


def _adapter_export_options(profile: str, features: set[str]) -> list[dict[str, str]]:
    """[{key, label}] adapter exports offered for a profile, from the registry,
    kept to those whose feature the person has switched on.

    The registry says what exists; the groups say who may use it. (A hub table
    of grants sat here once and hid every export, because nothing wrote to
    it; the groups are SRAM's, and their admins write them.)
    """
    from metaseed import adapters

    return [
        {"key": action.key, "label": action.label}
        for action in adapters.actions_for_profile(profile, kind="export")
        if feature_of_action(action.key) in features
    ]


@router.get("/{dataset_id}/export/adapter/{fmt}")
async def dataset_export_adapter(
    request: Request,
    dataset_id: str,
    fmt: str,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Export the dataset via a metaseed integration adapter, as a zip of files.

    Formats are declared in metaseed's adapter registry; a new exporter appears
    here by declaring itself upstream, not by editing this route.
    """
    import zipfile
    from io import BytesIO

    from fastapi.responses import StreamingResponse
    from metaseed import MetaseedClient, adapters

    action = adapters.find_action(fmt)
    if action is None or action.kind != "export":
        raise HTTPException(status_code=404, detail=f"Unknown export format: {fmt}")
    if feature_of_action(fmt) not in granted(request):
        raise HTTPException(status_code=403, detail=_not_granted(feature_of_action(fmt)))

    dataset = await get_dataset_for_user(dataset_id, session, user)

    # Gate on the same predicate that renders the buttons, so a hand-typed format
    # cannot run an exporter against a profile it was never meant for.
    if action not in adapters.actions_for_profile(dataset.profile, kind="export"):
        raise HTTPException(
            status_code=404,
            detail=f"{fmt} export is not available for the {dataset.profile} profile.",
        )

    state = await ensure_dataset_facade(dataset, session)
    # from_facade, not __new__ plus a private attribute — the same fork the
    # metaseed review retired from metaseed's own routes.
    client = MetaseedClient.from_facade(state.get_or_create_facade())

    try:
        export_fn = action.resolve()
    except ModuleNotFoundError as exc:  # optional extra not installed
        raise HTTPException(
            status_code=400,
            detail=f"{fmt} export requires the matching metaseed extra.",
        ) from exc
    except (ImportError, AttributeError) as exc:
        raise HTTPException(status_code=500, detail=f"{fmt} export is misconfigured.") from exc

    try:
        files: dict[str, str] = export_fn(client)
    except Exception as exc:  # a plugin failure degrades to an error, not a 500 stack
        raise HTTPException(status_code=500, detail=f"{fmt} export failed: {exc}") from exc

    if not files:
        raise HTTPException(
            status_code=400,
            detail=f"Nothing to export for {fmt}: the dataset is empty or does "
            f"not match this format's expected structure.",
        )

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            # Never let an exporter-supplied name escape the archive root.
            from pathlib import PurePosixPath

            archive.writestr(PurePosixPath(name).name, content)
    buffer.seek(0)

    stem = safe_filename(dataset.name, fallback="dataset")
    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{stem}-{fmt}.zip"'},
    )


@router.post("/{dataset_id}/import")
async def dataset_import_into_existing(
    request: Request,
    dataset_id: str,
    session: DbSession,
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
) -> Response:
    """Import data from file into an existing dataset.

    Supports JSON, YAML, and Excel files. Adds entities to the existing dataset.
    """
    import html
    import json

    import yaml

    try:
        validate_csrf_or_error(request)
    except Exception:
        return csrf_error_response()

    dataset = await get_dataset_for_editor(dataset_id, session, user)

    # Read file content (capped to avoid reading an unbounded upload into memory)
    try:
        content = await read_upload_capped(file)
    except HTTPException as exc:
        return HTMLResponse(
            f"<div class='notification error'>{exc.detail}</div>", status_code=exc.status_code
        )
    filename = file.filename or ""

    # Get dataset state first: it is what knows the root entity. Deriving that
    # from a built-in SpecLoader instead raised SpecLoadError for every dataset
    # built on a hub draft or published spec, whose profile is the spec's name.
    # The write-path loader refuses when a stored node did not load: this route
    # saves below, and saving a partial load is what deletes the skipped nodes.
    try:
        state = await ensure_dataset_facade_for_write(dataset, session)
    except HTTPException as exc:
        return HTMLResponse(
            f"<div class='notification error'>{html.escape(str(exc.detail))}</div>",
            status_code=exc.status_code,
        )
    facade = state.get_or_create_facade()

    # The default type for payloads without a _type marker (a profile name is
    # never an entity type), and the first type processed so children attach.
    root_types = state.get_root_entity_types()
    root_entity = root_types[0] if root_types else "Investigation"

    # Parse based on file type
    entities_by_type: dict[str, list[dict[str, Any]]] = {}

    try:
        data: Any = None
        if filename.endswith((".yaml", ".yml")):
            data = yaml.safe_load(content.decode("utf-8"))
        elif filename.endswith(".json"):
            data = json.loads(content.decode("utf-8"))
        elif filename.endswith((".xlsx", ".xls")):
            entities_by_type = parse_workbook_sheets(
                content,
                profile=dataset.profile,
                version=dataset.version,
                facade=facade,
            )
        else:
            return HTMLResponse(
                "<div class='notification error'>Unsupported file format</div>",
                status_code=400,
            )

        if isinstance(data, list):
            # A bare list of entities, the natural shape of an entity export;
            # without this branch it matched nothing and imported silently zero.
            entities_by_type = group_entities_by_type(data, root_entity)
        elif isinstance(data, dict):
            if "entities" in data:
                entities_by_type = group_entities_by_type(data["entities"], root_entity)
            else:
                # Single entity - use root entity type
                entities_by_type[root_entity] = [data]

    except Exception as e:
        # Parse exceptions embed excerpts of the uploaded file, so the text must
        # be escaped before it lands in the HTMX swap target.
        logger.exception(f"Failed to parse import file: {e}")
        return HTMLResponse(
            f"<div class='notification error'>Parse error: {html.escape(str(e)[:200])}</div>",
            status_code=400,
        )

    imported_count, errors = add_entities_in_order(state, facade, entities_by_type, root_entity)

    # Save to database with version history
    await save_dataset_state(session, dataset, state, user)

    if errors:
        msg = f"Imported {imported_count} entities with {len(errors)} errors"
        logger.warning(f"Import errors: {errors[:5]}")
    else:
        msg = f"Successfully imported {imported_count} entities"

    return HTMLResponse(f"<div class='notification success'>{msg}</div>")


# =============================================================================
# Member Management Routes
# =============================================================================
