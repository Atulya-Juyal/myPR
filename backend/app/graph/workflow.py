"""Compiled LangGraph StateGraph assembly for autonomous PR reviews."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.graph.nodes import create_graph_nodes
from app.graph.state import ReviewGraphDeps, ReviewState


def build_review_graph(deps: ReviewGraphDeps) -> Any:
    """Compile and return the PR-Lens LangGraph workflow bound to `deps`."""
    nodes = create_graph_nodes(deps)
    builder = StateGraph(ReviewState)

    builder.add_node("parse_and_validate", nodes["parse_and_validate"])
    builder.add_node("fetch_pr_data", nodes["fetch_pr_data"])
    builder.add_node("load_sample_fixture", nodes["load_sample_fixture"])
    builder.add_node("triage_and_plan", nodes["triage_and_plan"])
    builder.add_node("analyze_file", nodes["analyze_file"])
    builder.add_node("verify_and_deduplicate", nodes["verify_and_deduplicate"])
    builder.add_node("synthesize_summary", nodes["synthesize_summary"])

    builder.add_edge(START, "parse_and_validate")
    builder.add_conditional_edges(
        "parse_and_validate",
        nodes["route_source"],
        {
            "fetch_pr_data": "fetch_pr_data",
            "load_sample_fixture": "load_sample_fixture",
        },
    )
    builder.add_edge("fetch_pr_data", "triage_and_plan")
    builder.add_edge("load_sample_fixture", "triage_and_plan")
    builder.add_conditional_edges("triage_and_plan", nodes["route_after_triage"], ["analyze_file"])
    builder.add_edge("analyze_file", "verify_and_deduplicate")
    builder.add_edge("verify_and_deduplicate", "synthesize_summary")
    builder.add_edge("synthesize_summary", END)

    return builder.compile()
