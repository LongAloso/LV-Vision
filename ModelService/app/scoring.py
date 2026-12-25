"""How well found boxes fit the boxes people approved."""

RIGHT_OVERLAP = 0.5
UNDECIDED = 0.25  # when there is nothing to choose a confidence by


def overlap(one, other) -> float:
    width = min(one[2], other[2]) - max(one[0], other[0])
    height = min(one[3], other[3]) - max(one[1], other[1])
    if width <= 0 or height <= 0:
        return 0.0
    area = lambda box: (box[2] - box[0]) * (box[3] - box[1])
    return width * height / (area(one) + area(other) - width * height)


class Score:
    def __init__(self, kinds) -> None:
        self.kinds = {kind: {"real": 0, "found": 0, "said": 0} for kind in kinds}

    def add(self, approved: list[dict], found: list[dict]) -> None:
        """One picture. Each real thing counts once, for the surest box that covers it."""
        for kind, count in self.kinds.items():
            left = [item["box"] for item in approved if item["kind"] == kind]
            said = sorted((item for item in found if item["kind"] == kind), key=lambda item: -item["confidence"])
            count["real"] += len(left)
            count["said"] += len(said)
            for item in said:
                best = max(left, key=lambda box: overlap(box, item["box"]), default=None)
                if best and overlap(best, item["box"]) >= RIGHT_OVERLAP:
                    left.remove(best)
                    count["found"] += 1

    def total(self) -> dict:
        return percents({key: sum(count[key] for count in self.kinds.values()) for key in ("real", "found", "said")})

    def result(self) -> dict:
        return {**self.total(), "kinds": [{"kind": kind, **percents(count)} for kind, count in self.kinds.items()]}


def best_confidence(shots: list[tuple[list[dict], list[dict]]], kinds) -> dict:
    """From which confidence on boxes should count, so that both percentages are good. `shots`: approved and found boxes."""
    tried = []
    for step in range(1, 20):
        confidence, score = round(step * 0.05, 2), Score(kinds)
        for approved, found in shots:
            score.add(approved, [item for item in found if item["confidence"] >= confidence])
        result = score.result()
        balance = 2 * result["found"] / (result["real"] + result["said"]) if result["real"] else 0
        tried.append({"confidence": confidence, "balance": round(balance, 4), "foundPercent": result["foundPercent"],
                      "rightPercent": result["rightPercent"]})
    best = max(tried, key=lambda item: item["balance"])  # the lowest of equals
    return {"confidence": best["confidence"] if best["balance"] else UNDECIDED, "tried": tried}


def percents(count: dict) -> dict:
    share = lambda whole: round(100 * count["found"] / whole, 1) if whole else None
    return {**count, "foundPercent": share(count["real"]), "rightPercent": share(count["said"])}
