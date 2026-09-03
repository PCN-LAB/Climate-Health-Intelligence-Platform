from typing import Literal

from fastapi import APIRouter, Query

from app.modules.graph import service

router = APIRouter(tags=["graph"])

Mode = Literal["real", "synthetic"]
_MODE_DESC = "'real' (default) queries the real KG store (pipeline/kg/out/); 'synthetic' queries the demo KG store (pipeline/kg/out_synthetic/), 4xx if it hasn't been built yet."


@router.get("/api/graph/meta")
def graph_meta(mode: Mode = Query("real", description=_MODE_DESC)):
    return service.get_meta(mode)


@router.get("/api/graph/schema")
def graph_schema(mode: Mode = Query("real", description=_MODE_DESC)):
    return service.get_schema(mode)


@router.get("/api/graph/pathway")
def graph_pathway(include_grounding: bool = Query(True), mode: Mode = Query("real", description=_MODE_DESC)):
    return service.get_pathway(include_grounding, mode)


@router.get("/api/graph")
def graph_endpoint(
    focus: str | None = Query(None),
    depth: int = Query(1, ge=1, le=3),
    district: str | None = Query(None),
    category: str | None = Query(None),
    epiweek: str | None = Query(None),
    edge_types: str | None = Query(None, description="Comma-separated allow-list of edge `type` values, e.g. EXACTMATCH,SUBCLASS_OF"),
    exclude_edge_types: str | None = Query(None, description="Comma-separated deny-list, e.g. REPORTS,MEASURES. Ignored if edge_types is also given."),
    mode: Mode = Query("real", description=_MODE_DESC),
):
    return service.get_graph(focus, depth, district, category, epiweek, edge_types, exclude_edge_types, mode)


@router.get("/api/graph/search")
def graph_search(q: str = Query(...), limit: int = Query(20, ge=1, le=100), mode: Mode = Query("real", description=_MODE_DESC)):
    return service.search(q, limit, mode)


@router.get("/api/graph/node/{node_id:path}")
def graph_node_detail(node_id: str, mode: Mode = Query("real", description=_MODE_DESC)):
    return service.get_node_detail(node_id, mode)


@router.get("/api/graph/path")
def graph_path(
    from_: str = Query(..., alias="from"),
    to: str = Query(...),
    max_hops: int = Query(4, ge=1, le=8),
    mode: Mode = Query("real", description=_MODE_DESC),
):
    return service.find_path(from_, to, max_hops, mode)


@router.get("/api/graph/observation/sample")
def graph_observation_sample(
    district: str | None = Query(None),
    category: str | None = Query(None),
    epiweek: str | None = Query(None),
    limit: int = Query(3, ge=1, le=20),
    mode: Mode = Query("real", description=_MODE_DESC),
):
    return service.find_sample_observations(district, category, epiweek, limit, mode)


@router.get("/api/graph/observation/{obs_id:path}")
def graph_observation_detail(obs_id: str, mode: Mode = Query("real", description=_MODE_DESC)):
    return service.get_observation(obs_id, mode)
