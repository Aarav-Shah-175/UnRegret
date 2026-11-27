"""Tests for Phase 1 clickable UI skin, formatting, and CSP-safe templates."""

from django.test import Client

from config.skin_data import compute_sample_allocation, format_inr


def test_format_inr_indian_grouping() -> None:
    """INR helper formats amounts with Indian lakh/crore grouping."""
    assert format_inr(800) == "₹800"
    assert format_inr(2400) == "₹2,400"
    assert format_inr(15000) == "₹15,000"
    assert format_inr(123456) == "₹1,23,456"


def test_sample_allocation_caps_at_cost_and_computes_leftover() -> None:
    """Sample allocation formula matches engine constraints."""
    result = compute_sample_allocation(6000)
    assert result["total_allocated"] <= 6000
    assert result["total_allocated"] + result["leftover"] == 6000
    for item in result["items"]:
        assert item["suggested_share"] <= item["cost"]


def test_all_phase1_skin_routes_render_cleanly(client: Client) -> None:
    """Every Phase 1 screen returns 200 without inline event handlers or CDN links."""
    routes = [
        "/",
        "/skin/dashboard/",
        "/skin/onboarding/",
        "/skin/ledger/",
        "/skin/ledger/?filter=ending",
        "/skin/ledger/?empty=1",
        "/skin/ledger/ironcore-gym/",
        "/skin/queue/",
        "/skin/allocation/",
        "/skin/report/",
        "/skin/settings/",
    ]
    for url in routes:
        resp = client.get(url)
        assert resp.status_code == 200, f"Expected 200 for {url}"
        html = resp.content.decode("utf-8")
        assert "https://" not in html, f"External CDN URL leaked into {url}"
        assert "onclick=" not in html.lower(), f"Inline onclick handler found in {url}"
        assert "linear-gradient" not in html.lower(), f"Gradient found in {url}"


def test_htmx_checkin_and_queue_partials(client: Client) -> None:
    """HTMX partial endpoints update sample cards cleanly."""
    checkin_resp = client.post(
        "/skin/checkin/ironcore-gym/",
        {"choice": "yes"},
        HTTP_HX_REQUEST="true",
    )
    assert checkin_resp.status_code == 200
    assert "logged another session" in checkin_resp.content.decode("utf-8")

    queue_resp = client.post(
        "/skin/queue/q-figma/action/",
        {"action": "confirm"},
        HTTP_HX_REQUEST="true",
    )
    assert queue_resp.status_code == 200
    assert "Confirmed Figma Starter Seat" in queue_resp.content.decode("utf-8")


def test_unknown_skin_slug_returns_404(client: Client) -> None:
    """Unknown commitment or queue IDs return 404."""
    assert client.get("/skin/ledger/does-not-exist/").status_code == 404
    assert client.post("/skin/queue/unknown-id/action/", {"action": "confirm"}).status_code == 404
