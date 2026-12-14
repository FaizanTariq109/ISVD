"""Training objectives and calibration for project-separated development experiments."""

import numpy as np
from scipy.special import expit, logit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
import torch
from torch import nn
import torch.nn.functional as F


def objective(kind, positive, total, device):
    if kind == "ce":
        return nn.CrossEntropyLoss()
    counts = torch.tensor([total - positive, positive], dtype=torch.float32, device=device)
    if kind == "legacy-weighted":
        return nn.CrossEntropyLoss(weight=counts[0] / counts)
    weights = total / (2 * counts)

    def loss(logits, labels):
        likelihood = F.cross_entropy(logits, labels, reduction="none")
        focus = (1 - torch.exp(-likelihood)).square() if kind == "focal" else 1
        return (weights[labels] * focus * likelihood).mean()

    return loss


def score_logits(scores):
    return logit(np.clip(scores, 1e-7, 1 - 1e-7))


def fit_calibration(truth, scores):
    model = LogisticRegression(random_state=2026).fit(score_logits(scores).reshape(-1, 1), truth)
    slope = float(model.coef_[0, 0])
    if slope <= 0:
        return {"slope": 0., "intercept": float(logit(truth.mean()))}
    return {"slope": slope, "intercept": float(model.intercept_[0])}


def calculate(scores, calibration):
    return expit(calibration["slope"] * score_logits(scores) + calibration["intercept"])


def operating_point(truth, probabilities):
    order = np.argsort(-probabilities, kind="stable")
    y, p = truth[order], probabilities[order]
    positive = int(y.sum())
    ends = np.r_[np.flatnonzero(np.diff(p)), len(p) - 1]
    cumulative = np.cumsum(y)
    best = (0., 0., float(np.nextafter(1., np.inf)))
    for i in ends:
        hits = int(cumulative[i])
        fpr = (i + 1 - hits) / (len(y) - positive)
        if fpr <= .25:
            best = max(best, (2 * hits / (i + 1 + positive), -fpr, float(p[i])))
    return best[2]


def calibration_metrics(truth, raw, calibrated):
    return {"raw_brier": float(brier_score_loss(truth, raw)), "brier": float(brier_score_loss(truth, calibrated)),
            "raw_log_loss": float(log_loss(truth, raw)), "log_loss": float(log_loss(truth, calibrated))}


def prevalence_scenarios(tpr, fpr):
    projections = {}
    for prevalence in (.005, .01, .04, .10):
        tp = prevalence * tpr
        fp = (1 - prevalence) * fpr
        projections[str(prevalence)] = {"precision": tp / (tp + fp) if tp + fp else 0.,
                                        "f1": 2 * tp / (tp + fp + prevalence)}
    return projections
