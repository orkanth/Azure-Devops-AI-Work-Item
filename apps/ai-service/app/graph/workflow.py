from typing import Any


from app.graph.state import DevFlowState
from app.graph.nodes import create_graph_nodes
from app.graph.edges import route_after_supervisor
from app.graph.checkpoint import create_checkpointer
from langgraph.graph import StateGraph, END


import logging

logger = logging.getLogger(__name__)


def build_workflow(
    supervisor_agent: Any,
    work_items_agent: Any,
    users_agent: Any,
    rag_agent: Any,
    generation_agent: Any | None = None,
    documents_agent: Any | None = None,
    jira_agent: Any | None = None,
    checkpointer: Any | None = None,
):
    """
    Build and compile the DevFlow AI LangGraph workflow.
    """

    nodes = create_graph_nodes(
        supervisor_agent=supervisor_agent,
        work_items_agent=work_items_agent,
        users_agent=users_agent,
        rag_agent=rag_agent,
        generation_agent=generation_agent,
        documents_agent=documents_agent,
        jira_agent=jira_agent,
    )
    if jira_agent is not None and "jira" not in nodes:
        raise ValueError("Jira node is missing from create_graph_nodes().")

    logger.info("Registered graph nodes: %s", list(nodes.keys()))

    if "initialize_request" not in nodes:
        raise ValueError(
            "initialize_request node is missing from create_graph_nodes()."
        )

    graph = StateGraph(DevFlowState)

    # Register all graph nodes.
    for node_name, node_function in nodes.items():
        graph.add_node(node_name, node_function)

    # Every request starts with the Supervisor.
    graph.set_entry_point("initialize_request")
    graph.add_edge("initialize_request", "supervisor")

    # Route the Supervisor's decision.
    graph.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {
            "work_items": "work_items",
            "users": "users",
            "rag": "rag",
            "generation": "generation",
            "documents": "documents",
            "jira": "jira",
            "response": "response",
        },
    )

    # Specialist agents finish the request.
    graph.add_edge("work_items", END)
    graph.add_edge("users", END)
    graph.add_edge("rag", END)
    graph.add_edge("documents", END)
    graph.add_edge("generation", END)
    graph.add_edge("jira", END)

    # Save clarification/error responses before finishing.
    graph.add_edge("response", END)

    active_checkpointer = (
        checkpointer if checkpointer is not None else create_checkpointer()
    )

    logger.info(
        "Compiling DevFlow AI workflow with checkpointer: %s",
        type(active_checkpointer).__name__,
    )
    return graph.compile(checkpointer=active_checkpointer)
