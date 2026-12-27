from collections import defaultdict
from html import escape


def node(name):
    kind, _, label = name.partition(":")
    if not label:
        return f'<span class="vertex">{escape(name)}</span>'
    return f'<span class="vertex"><small>{escape(kind)}</small>{escape(label)}</span>'


def path_view(path, graph):
    words = path.split()
    nodes = [word for word in words if word in graph]
    if len(nodes) < 2:
        return node(path)
    parts = [node(nodes[0])]
    for left, right in zip(nodes, nodes[1:]):
        edge = None
        for src, dst, arrow in [(left, right, "→"), (right, left, "←")]:
            for data in graph.get_edge_data(src, dst, default={}).values():
                if data["relation"] in words:
                    edge = (data["relation"], arrow)
                    break
            if edge:
                break
        if edge:
            label, direction = edge
            parts.append(f'<span class="link-label">{escape(label)}<b>{direction}</b></span>')
        elif right == "element:general":
            parts.append('<span class="link-label">also check</span>')
        else:
            return f'<span class="path-note">{escape(path)}</span>'
        parts.append(node(right))
    return "".join(parts)


def trace_view(turn, graph):
    if turn.get("clarification"):
        return "Waiting for clarification before retrieval."
    intent = turn.get("plan", {}).get("intent", "lookup")
    stop = turn.get("planner_stop", "")
    steps = []
    for i, step in enumerate(turn["trace"], 1):
        action = step.get("action")
        if not isinstance(action, str):
            steps.append(f'<div class="step">{i}. Planner stopped</div>')
            continue
        if action.startswith("expand "):
            _, start, relation = action.split(maxsplit=2)
            label = f'{node(start)}<small>Follow {escape(relation)}</small>'
        else:
            label = escape({"next_batch": "Next FAISS results", "stop": "Stop"}.get(action, action))
        added, removed = len(step["added"]), len(step["displaced"])
        tokens = step["tokens"]
        steps.append(
            f'<div class="step"><strong>{i}. {label}</strong>'
            f'<small>{added} added, {removed} displaced<br>{tokens:,} tokens</small></div>'
        )
    if not steps:
        steps.append('<div class="step">Direct catalog lookup</div>')
    timeline = '<span aria-hidden="true">→</span>'.join(steps)
    origins = defaultdict(list)
    for key, paths in turn["evidence_paths"].items():
        for path in dict.fromkeys(paths):
            origins[path].append(key)
    rows = []
    for path, ids in origins.items():
        labels = ", ".join(escape(key) for key in ids)
        rows.append(
            f'<div class="route"><div class="path">{path_view(path, graph)}</div>'
            f'<small>Passages: {labels}</small></div>'
        )
    return (
        f'<div class="trace-view"><strong>Planner actions</strong> / {escape(intent)}'
        f'<div class="steps" tabindex="0">{timeline}</div>'
        f'<p>Stopped: {escape(stop)}. Final evidence: {turn["tokens"]:,} tokens.</p>'
        '<strong>Evidence paths</strong><div class="routes" tabindex="0">'
        + "".join(rows) + "</div></div>"
    )
