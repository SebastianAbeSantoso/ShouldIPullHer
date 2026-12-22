from collections import defaultdict


class Objectives:
    def __init__(self, proposals, options, evidence, selected):
        self.goals = []
        self.matches = {}
        for row in proposals:
            kind, scopes = row["required"], row["scopes"]
            valid = kind in ("one", "comparison", "all", "per_candidate")
            valid = valid and len(scopes) == len(set(scopes)) == (2 if kind == "comparison" else 1)
            for scope in scopes:
                if kind in ("all", "per_candidate") and not scope.startswith(("expand ", "rewards ")):
                    valid = False
                if scope.startswith("passage ") and scope[8:] in selected:
                    self.matches[scope] = {evidence[scope[8:]].record_id: [{scope[8:]}]}
                elif scope in options:
                    groups = defaultdict(list)
                    for ids, _, _ in options[scope]:
                        if ids:
                            groups[evidence[ids[-1]].record_id].append(set(ids))
                    self.matches[scope] = groups
                else:
                    valid = False
            goal = dict(target=row["target"], required=kind if valid else "unknown",
                        scopes=scopes if valid else [])
            if goal not in self.goals:
                self.goals.append(goal)

    def report(self, items, used):
        selected = {item.id for item in items}
        rows = []
        for goal in self.goals:
            kind, scopes = goal["required"], goal["scopes"]
            retained, missing, pending = {}, [], []
            for scope in scopes:
                found = {}
                for record, alternatives in self.matches[scope].items():
                    proof = next((ids for ids in alternatives if ids <= selected), None)
                    if proof:
                        found[record] = sorted(proof)
                    else:
                        missing.append(record)
                retained[scope] = found
                if scope not in used and not scope.startswith("passage ") and (
                    not found or kind in ("all", "per_candidate")
                ):
                    pending.append(scope)
            if kind == "unknown":
                status = "unknown"
            elif pending:
                status = "pending"
            elif kind == "all":
                status = "complete"
            elif kind == "per_candidate":
                status = "complete" if not missing and any(retained.values()) else "incomplete"
            elif kind == "comparison":
                left, right = retained.values()
                status = "complete" if left and right and len(set(left) | set(right)) >= 2 else "incomplete"
            else:
                status = "complete" if any(retained.values()) else "incomplete"
            rows.append(dict(**goal, status=status, pending=pending, retained=retained,
                             matched=sum(len(self.matches[s]) for s in scopes),
                             kept=sum(map(len, retained.values())), missing=missing))
        return rows


def coverage(rows):
    return sum(row["status"] == "complete" for row in rows) / len(rows) if rows else None
