import server.observability as observability


def test_set_redacted_previews_strips_phi(monkeypatch):
    captured = {}

    monkeypatch.setattr(observability, "_laminar_is_initialized", lambda: True)
    monkeypatch.setattr(
        observability,
        "_call_laminar",
        lambda _method_names, payload: captured.setdefault("payload", payload),
    )

    observability.set_redacted_previews(
        input_text="Patient Maria Santos DOB 05/14/1972 Member ID UHC-9928374",
        output_text="Approved for Maria Santos",
        demographics={
            "name": "Maria Santos",
            "first_name": "Maria",
            "last_name": "Santos",
            "dob": "1972-05-14",
            "member_id": "UHC-9928374",
        },
    )

    payload = captured["payload"]
    assert "Maria" not in payload["input_preview"]
    assert "05/14/1972" not in payload["input_preview"]
    assert "UHC-9928374" not in payload["input_preview"]
    assert "Maria" not in payload["output_preview"]
