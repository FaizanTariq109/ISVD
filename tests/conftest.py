from dataclasses import replace
from threading import Event

import pytest

from isvd.model import Prediction
from isvd.tree_graph import TreeExtractor

BENIGN = "int bounded_sum(const int *values, unsigned count) {\n    int total = 0;\n    for (unsigned i = 0; values && i < count; ++i) {\n        if (values[i] >= 0 && values[i] <= 10 && total <= 100) total += values[i];\n    }\n    return total;\n}\n"
REVIEW = "void copy_name(char *out, const char *name) {\n    strcpy(out, name);\n}\n"
PREDICTION = Prediction(True, 0.82, 0.62, "fixture-model", TreeExtractor.schema, "fixture-digest", 0.25)


class FixtureModel:
    version = PREDICTION.model_version

    def predict(self, graph):
        flagged = any(node.token == "strcpy" for node in graph.nodes)
        return replace(PREDICTION, flagged=flagged, score=.82 if flagged else .29)


class FixtureOllama:
    model = "phi3:mini"

    def ready(self):
        return False

    def explain(self, source, prediction, cancel: Event):
        return {"status": "unavailable", "reason": "The local explanation service is unavailable."}


@pytest.fixture
def base_model():
    return FixtureModel()
