"""Public feedback tests use synthetic results, never real desktop input."""

import copy
import json

import anyio
import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from minano_computer_use import win32
from minano_computer_use.output import bound_result, compact_action_feedback
from minano_computer_use.runtime import Runtime
from minano_computer_use.server import _response, create_server

BINDING = {"hwnd": 123, "pid": 456, "process_creation_time": 134387468188212291}


def screenshot_metadata(**extra):
    return {
        **BINDING,
        "target": "hwnd:123",
        "capture_id": "abc01234567890123456789012345678",
        "timestamp": 1797304455.3,
        "capture_backend": "mss",
        "output_size": [800, 560],
        "physical_transform": {"origin": [373, 255], "output_to_physical_scale": [3.0, 3.0]},
        "window_rect": [373, 255, 2773, 1935],
        "window_rect_format": "left_top_right_bottom",
        "window_rect_space": "physical_screen",
        "surface_size": [2400, 1680],
        "original_size": [2400, 1680],
        "dpi": 144,
        "scale": [1 / 3, 1 / 3],
        "frame_id": "1234567890abcdef1234567890abcdef",
        "timestamp_monotonic": 369858.8228984,
        "completed_monotonic": 369859.1229445,
        "origin": [373, 255],
        "origin_space": "physical_screen",
        "surface_bounds": [0, 0, 2400, 1680],
        "surface_bounds_format": "left_top_right_bottom",
        "surface_bounds_space": "surface_pixels",
        "region": [0, 0, 2400, 1680],
        "region_format": "left_top_right_bottom",
        "region_result_space": "surface_pixels",
        "requested_region_space": "surface",
        "region_space": "surface",
        "scale_from": "cropped_surface_pixels",
        "scale_to": "output_pixels",
        "width": 800,
        "height": 560,
        "capture_surface": "screen_composite",
        "coordinate_space": "surface_pixels",
        "occluded": None,
        "occlusion_free": False,
        "format": "jpeg",
        "quality": 75,
        "quality_applied": True,
        "fallbacks": [],
        "mime_type": "image/jpeg",
        "image_bytes": 40000,
        **extra,
    }


def sample_batch():
    entries = []
    for index, action in enumerate(("force_focus", "key", "text", "key")):
        requested = (0, 4, 100, 2)[index]
        events = [
            {
                "requested_vk": 17,
                "w_vk": 0,
                "w_scan": 29,
                "flags": 8,
                "phase": "down",
                "accepted": True,
            }
            for _ in range(requested if action == "key" else 0)
        ]
        entries.append(
            {
                "index": index,
                "started_at": 123.123456789,
                "finished_at": 124.123456789,
                "result": {
                    "status": "verified" if index == 0 else "invoked",
                    "operation": action,
                    "method": "AttachThreadInput+SetForegroundWindow"
                    if index == 0
                    else "SendInput",
                    "delivery": "native",
                    "call_id": "same-call-id",
                    "target_binding": dict(BINDING),
                    "may_have_acted": True,
                    "consumption_verified": False,
                    "fallbacks": [],
                    "receipt": {
                        "requested_events": requested,
                        "accepted_events": requested,
                        "unknown_events": 0,
                        "consumption_verified": False,
                        "phases": {
                            "down": {
                                "requested": requested // 2,
                                "accepted": requested // 2,
                                "unknown": 0,
                            },
                            "up": {
                                "requested": requested // 2,
                                "accepted": requested // 2,
                                "unknown": 0,
                            },
                            "other": {"requested": 0, "accepted": 0, "unknown": 0},
                        },
                        "requested_seconds": 0,
                        "dispatch_interval_seconds": 0.000123,
                        "events": events,
                        "events_omitted": requested if action == "text" else 0,
                    },
                },
            }
        )
    return {
        "status": "ok",
        "operation": "act",
        "method": "native",
        "delivery": "native",
        "may_have_acted": True,
        "call_id": "same-call-id",
        "started_at": 123.123456789,
        "finished_at": 124.123456789,
        "data": {
            "requested": 4,
            "attempted": 4,
            "completed": 4,
            "stopped_early": False,
            "results": entries,
            "cleanup": {"status": "ok", "operation": "release_all", "data": {"released": 0}},
            "after": screenshot_metadata(),
        },
    }


def test_compact_halves_four_action_reply_without_mutating_internal_result():
    original = sample_batch()
    saved = copy.deepcopy(original)
    compact = _response(original, "act", compact_feedback=True).structuredContent
    detailed = _response(original, "act").structuredContent
    assert len(json.dumps(compact)) < len(json.dumps(detailed)) / 2
    assert original == saved
    assert compact["target_binding"]["process_creation_time"] == str(
        BINDING["process_creation_time"]
    )
    for entry in compact["data"]["results"]:
        assert set(entry) == {"index", "result"}
        outcome = entry["result"]
        assert "target_binding" not in outcome and "call_id" not in outcome
        if entry["index"] != 0:
            assert "events" not in outcome["receipt"]
            assert outcome["receipt"]["accepted_events"] == (0, 4, 100, 2)[entry["index"]]
        assert outcome["may_have_acted"] and outcome["consumption_verified"] is False
    assert compact["data"]["after"]["capture_id"] == original["data"]["after"]["capture_id"]
    assert (
        compact["data"]["after"]["physical_transform"]
        == original["data"]["after"]["physical_transform"]
    )
    assert "frame_id" not in compact["data"]["after"]
    assert compact["data"]["cleanup"]["status"] == "ok"
    assert "events" in detailed["data"]["results"][0]["result"]["receipt"]


def test_compact_preserves_multi_target_failure_cancel_and_cleanup():
    value = sample_batch()
    last = value["data"]["results"][-1]["result"]
    last["target_binding"] = {**BINDING, "hwnd": 789}
    last.update(
        status="unknown", cancelled=True, error={"code": "CANCELLED"}, release_unconfirmed=True
    )
    last["receipt"]["accepted_events"] = None
    last["receipt"]["unknown_events"] = 10
    value.update(status="partial", cancelled=True)
    value["data"]["cleanup"] = {
        "status": "unknown",
        "operation": "release_all",
        "release_unconfirmed": True,
        "error": {"code": "RELEASE_FAILED"},
    }
    compact = compact_action_feedback(value)
    assert "target_binding" not in compact
    assert compact["data"]["results"][-1]["result"]["target_binding"]["hwnd"] == 789
    outcome = compact["data"]["results"][-1]["result"]
    assert outcome["receipt"]["accepted_events"] is None
    assert outcome["receipt"]["unknown_events"] == 10
    assert outcome["cancelled"] and outcome["release_unconfirmed"]
    assert compact["data"]["cleanup"] == value["data"]["cleanup"]


def test_compact_play_preserves_recording_and_application_data():
    batch = sample_batch()
    app_data = {"operation": "act", "data": {"results": []}, "receipt": {"events": [1]}}
    batch["data"]["results"][0]["result"]["data"] = app_data
    value = {
        "status": "ok",
        "operation": "play",
        "data": {
            "actions": batch,
            "capture": {"metadata": {"mp4_path": "example.mp4", "physical_transform": None}},
            "temporal_pairing": "independent timestamps; no strict action/frame pairing",
        },
    }
    compact = compact_action_feedback(value)
    assert compact["data"]["capture"] == value["data"]["capture"]
    assert compact["data"]["actions"]["data"]["results"][0]["result"]["data"] == app_data
    assert "receipt" not in compact["data"]["actions"]["data"]["results"][0]["result"]


@pytest.mark.parametrize("wrapper", ["screenshot", "act", "state"])
@pytest.mark.parametrize(
    "transform", [None, {"origin": [-100, 0], "output_to_physical_scale": [2, 2]}]
)
def test_tiny_budget_retains_complete_capture_reference(wrapper, transform):
    shot = screenshot_metadata(physical_transform=transform, optional_detail="x" * 15000)
    if wrapper == "screenshot":
        value = {"status": "ok", "operation": wrapper, "data": shot}
    elif wrapper == "state":
        value = {"status": "ok", "operation": wrapper, "data": {"screenshot": shot}}
    else:
        value = sample_batch()
        value["data"]["after"] = shot
    bounded = _response(
        value, wrapper, 2048, 4096, compact_feedback=wrapper == "act"
    ).structuredContent
    reference = bounded.get("capture_reference") or bounded.get("data", {}).get("capture_reference")
    if reference is None:
        data = bounded.get("data", {})
        screenshot = data.get("screenshot", data)
        reference = screenshot.get("capture_reference", screenshot)
    assert reference["capture_id"] == shot["capture_id"]
    assert reference["process_creation_time"] == str(BINDING["process_creation_time"])
    assert reference["physical_transform"] == transform
    assert reference["timestamp"] == shot["timestamp"]
    assert reference["output_size"] == shot["output_size"]


def test_impossible_capture_budget_reports_unavailable_without_losing_failure():
    value = sample_batch()
    value["status"] = "unknown"
    value["data"]["results"][0]["result"].update(status="unknown", error={"code": "SEND_FAILED"})
    value["data"]["after"]["target"] = "long exact identity " * 500
    bounded = bound_result(value, 2048, 4096)
    assert bounded["capture_reference_unavailable"] == "OUTPUT_BUDGET"
    assert "capture_reference" not in bounded
    assert bounded["status"] == "unknown" and bounded["may_have_acted"]
    assert bounded["data"]["first_failure"]["result"]["error"]["code"] == "SEND_FAILED"


def test_filtered_listing_keeps_minimized_filters_before_limit_and_does_not_change_resolution(
    monkeypatch,
):
    windows = [
        {"hwnd": 1, "title": "aux", "visible": False},
        {"hwnd": 2, "title": "", "visible": True},
        {"hwnd": 3, "title": "Editor", "visible": True, "minimized": True},
        {"hwnd": 4, "title": "Editor hidden", "visible": False},
        {"hwnd": 5, "title": "Browser", "visible": True},
    ]
    monkeypatch.setattr(win32, "list_windows", lambda: copy.deepcopy(windows))
    runtime = Runtime()
    runtime._window_details = lambda listed, operation: {
        "status": "ok",
        "operation": "list",
        "data": listed,
    }
    response = runtime.window("list", limit=1)
    assert response["data"] == [windows[2]]
    assert runtime.window("list", details=True)["data"] == [windows[2], windows[4]]
    assert runtime.window("list", show_hidden=True)["data"] == windows
    assert runtime.window("list", show_hidden="yes")["status"] == "refused"
    assert runtime.window("list", query="Browser")["data"] == [windows[4]]
    assert win32.resolve_window("hwnd:1")["hwnd"] == 1
    assert win32.resolve_window("Editor")["hwnd"] == 3
    with pytest.raises(win32.TargetError, match="windows match"):
        win32.resolve_window("Edit")


def test_protocol_wires_hidden_listing_and_default_compact(monkeypatch):
    class Native:
        def set_cancel_event(self, event):
            pass

        def execute(self, action, target, *, key_method="scancode", feedback="compact"):
            return sample_batch()["data"]["results"][1]["result"]

        def release_all(self):
            return {"status": "ok", "operation": "release_all"}

        def close(self):
            pass

    async def exercise():
        windows = [
            {"hwnd": 1, "pid": 2, "title": "Visible", "visible": True},
            {"hwnd": 3, "pid": 4, "title": "Aux", "visible": False},
        ]
        monkeypatch.setattr(win32, "list_windows", lambda: copy.deepcopy(windows))
        runtime = Runtime(native=Native())
        runtime._window_details = lambda listed, operation: {
            "status": "ok",
            "operation": "list",
            "data": listed,
        }
        async with create_connected_server_and_client_session(create_server(runtime)) as client:
            for feedback in ("compact", "detailed"):
                response = await client.call_tool(
                    "act",
                    {
                        "target": "fixture",
                        "native": True,
                        "actions": [{"action": "key", "key": "A"}],
                        "screenshot": False,
                        "feedback": feedback,
                    },
                )
                assert not response.isError
                outcome = response.structuredContent["data"]["results"][0]["result"]
                assert ("events" in outcome["receipt"]) is (feedback == "detailed")
            listing = await client.call_tool("window", {"action": "list", "show_hidden": True})
            assert not listing.isError
            assert listing.structuredContent["data"] == windows
            schemas = {tool.name: tool.inputSchema for tool in (await client.list_tools()).tools}
            assert schemas["window"]["properties"]["show_hidden"]["default"] is False

    anyio.run(exercise)


def test_output_budget_does_not_mistake_application_data_for_capture_provenance():
    value = {
        "status": "ok",
        "operation": "inspect",
        "data": {
            "application_payload": {
                "capture_id": "app-value",
                "physical_transform": {"user_data": True},
                "detail": "x" * 12000,
            }
        },
    }
    bounded = bound_result(value, 2048, 4096)
    assert "capture_reference" not in bounded
    assert bounded["operation"] == "inspect"
