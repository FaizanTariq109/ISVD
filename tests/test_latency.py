from evaluation.latency import measurement, summarize_measurements


def test_latency_preserves_explanation_status_alongside_stage_duration():
    job = {"stage_seconds": {"graph": 1.8, "classification": 0.2, "explanation": 4.0}}
    available = measurement(1, {"flagged": True, "explanation": {"status": "available"}}, job, 6.1)
    timeout = measurement(
        2, {"flagged": True, "explanation": {"status": "unavailable", "reason": "Timed out"}},
        job, 9.0,
    )

    assert available["stage_seconds"]["explanation"] == 4.0
    assert available["explanation"] == "available"
    result = summarize_measurements([available, timeout], explanations_enabled=True)
    assert result["detection_seconds"]["median"] == 2.0
    assert result["flagged_e2e_seconds"]["n"] == 2
    assert result["flagged_available_e2e_seconds"]["median"] == 6.1
    assert result["explanation_available"] == 1
    assert result["unavailable_reasons"] == {"Timed out": 1}
