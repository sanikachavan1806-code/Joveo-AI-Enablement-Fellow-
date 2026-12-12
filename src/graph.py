"""The LangGraph StateGraph. Routing decisions are conditional edges, not hidden in prompts.

intake -> assess_request -(clear?)-> clarify [PAUSE 1] -> resolve_answers -> plan_search
                         \\-yes------------------------------------------^
plan_search -> [approve_plan PAUSE 2 (optional)] -> fetch_postings -> filter_postings
filter_postings -(enough?)-> broaden -> fetch_postings   (max 2 retries)
                         \\-> prepare_analysis -> Send x N extract_skills -> compute_stats
                         \\-> finalize ("insufficient data")
compute_stats -> write_brief -> verify -(ok?)-> finalize | write_brief (retry once, then template)
"""
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.memory import InMemoryStore

from src.nodes.analysis import compute_stats, extract_skills, fan_out_skills, prepare_analysis
from src.nodes.brief import finalize, route_after_verify, verify, write_brief
from src.nodes.intake import assess_request, clarify, intake, resolve_answers, route_after_assess
from src.nodes.search import (approve_plan, broaden, fetch_postings, filter_postings, plan_search,
                              route_after_filter, route_after_plan)
from src.state import AgentState


def build_graph(checkpointer=None, store=None):
    g = StateGraph(AgentState)
    for name, fn in [("intake", intake), ("assess_request", assess_request), ("clarify", clarify),
                     ("resolve_answers", resolve_answers), ("plan_search", plan_search),
                     ("approve_plan", approve_plan), ("fetch_postings", fetch_postings),
                     ("filter_postings", filter_postings), ("broaden", broaden),
                     ("prepare_analysis", prepare_analysis), ("extract_skills", extract_skills),
                     ("compute_stats", compute_stats), ("write_brief", write_brief),
                     ("verify", verify), ("finalize", finalize)]:
        g.add_node(name, fn)

    g.add_edge(START, "intake")
    g.add_edge("intake", "assess_request")
    g.add_conditional_edges("assess_request", route_after_assess, {"clarify": "clarify", "plan_search": "plan_search"})
    g.add_edge("clarify", "resolve_answers")
    g.add_edge("resolve_answers", "plan_search")
    g.add_conditional_edges("plan_search", route_after_plan,
                            {"approve_plan": "approve_plan", "fetch_postings": "fetch_postings", "finalize": "finalize"})
    g.add_edge("approve_plan", "fetch_postings")
    g.add_edge("fetch_postings", "filter_postings")
    g.add_conditional_edges("filter_postings", route_after_filter,
                            {"broaden": "broaden", "analyse": "prepare_analysis", "finalize": "finalize"})
    g.add_edge("broaden", "fetch_postings")
    g.add_conditional_edges("prepare_analysis", fan_out_skills, ["extract_skills"])   # Send API fan-out
    g.add_edge("extract_skills", "compute_stats")                                      # fan-in (reducer merges)
    g.add_edge("compute_stats", "write_brief")
    g.add_edge("write_brief", "verify")
    g.add_conditional_edges("verify", route_after_verify, {"write_brief": "write_brief", "finalize": "finalize"})
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer or MemorySaver(), store=store or InMemoryStore())
