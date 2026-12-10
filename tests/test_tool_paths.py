"""End-to-end checks of the URLs the tools send to LibreNMS.

Tool arguments come from the model and may be prompt-injected, so a value must
never be able to steer a request to a different endpoint.
"""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import unquote

import httpx2
import pytest
import pytest_asyncio
from fastmcp.exceptions import ToolError

from librenms_mcp.librenms_client import LibreNMSClient
from tests.conftest import CONFIG

SVG = b"<svg xmlns='http://www.w3.org/2000/svg'/>"


def _librenms_default(request: httpx2.Request) -> httpx2.Response:
    """Answer like a LibreNMS with every device: a device record for lookups."""
    parts = request.url.path.split("/")
    if request.method == "GET" and len(parts) == 5 and parts[3] == "devices":
        name = unquote(parts[4])
        return httpx2.Response(
            200, json={"status": "ok", "devices": [{"device_id": 1, "hostname": name}]}
        )
    return httpx2.Response(200, json={"status": "ok"})


@pytest_asyncio.fixture(scope="module")
async def _librenms_transport():
    """Reuse one LibreNMSClient and httpx2.AsyncClient across this module."""
    LibreNMSClient._instance = None
    LibreNMSClient._initialized = False
    state: dict = {
        "handler": _librenms_default,
        "requests": [],
    }

    def transport(request: httpx2.Request) -> httpx2.Response:
        state["requests"].append(request)
        return state["handler"](request)

    client = LibreNMSClient(CONFIG)
    client.client = httpx2.AsyncClient(
        base_url=client.base_url, transport=httpx2.MockTransport(transport)
    )
    try:
        yield client, state
    finally:
        await client.close()
        LibreNMSClient._instance = None
        LibreNMSClient._initialized = False


@asynccontextmanager
async def _borrow(client: Any) -> AsyncGenerator[Any]:
    """Reuse an already-open session Client without re-initializing MCP per test."""
    yield client


@pytest.fixture
def server(tools_client, _librenms_transport):
    """Return (client_session, requests, set_handler) backed by a scripted LibreNMS."""
    client, state = _librenms_transport
    LibreNMSClient._instance = client
    LibreNMSClient._initialized = True
    requests: list[httpx2.Request] = []
    state["requests"] = requests
    state["handler"] = _librenms_default

    def set_handler(handler) -> None:
        state["handler"] = handler

    return tools_client, requests, set_handler


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args", "expected_path"),
    [
        (
            "device_get",
            {"hostname": "core1/discover"},
            "/api/v0/devices/core1%2Fdiscover",
        ),
        ("device_get", {"hostname": "sw#1"}, "/api/v0/devices/sw%231"),
        ("device_get", {"hostname": " sw1 "}, "/api/v0/devices/%20sw1%20"),
        ("oxidized_config_get", {"hostname": "a/b"}, "/api/v0/oxidized/config/a%2Fb"),
        (
            "ports_search_field",
            {"field": "ifAlias", "search": "uplink to core/1"},
            "/api/v0/ports/search/ifAlias/uplink%20to%20core%2F1",
        ),
    ],
)
async def test_string_arguments_stay_in_one_path_segment(
    server, tool, args, expected_path
):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool(tool, args, raise_on_error=False)
    assert [r.url.raw_path.decode().split("?")[0] for r in requests] == [expected_path]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("device_delete", {"hostname": ".."}),
        ("device_delete", {"hostname": "../rules/5"}),
        ("logs_eventlog", {"hostname": "../../devices/core1/discover"}),
        ("oxidized_config_get", {"hostname": "../../devices"}),
    ],
)
async def test_dot_segments_are_rejected_without_a_request(server, tool, args):
    """Behind a proxy that decodes %2F, '..%2F' would still walk up the path."""
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool(tool, args)
    assert "Invalid path segment" in str(result.data)
    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        # What LibreNMS answers when a proxy decodes %2F into an extra segment.
        httpx2.Response(500, json={"message": "Server Error"}),
        # A proxy rejecting the encoded slash in 'Te2/7' (not LibreNMS JSON).
        httpx2.Response(404, text="<html>Not Found</html>"),
    ],
)
async def test_port_graph_falls_back_on_500_and_proxy_404(server, failure):
    session, requests, set_handler = server
    set_handler(_fallback_handler(failure, "Te2/7"))
    async with _borrow(session) as client:
        await client.call_tool("port_graph", {"hostname": "sw1", "ifname": "Te2/7"})
    assert requests[-1].url.path == "/api/v0/portgroups/multiport/bits/9"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (httpx2.Response(401, json={"message": "Unauthenticated."}), "Unauthenticated"),
        # LibreNMS's own 404 is a real answer, not a proxy problem.
        (
            httpx2.Response(
                404, json={"status": "error", "message": "Port Po99 not found"}
            ),
            "not found",
        ),
    ],
)
async def test_port_graph_reports_real_errors_instead_of_falling_back(
    server, failure, message
):
    session, requests, set_handler = server
    set_handler(lambda _r: failure)
    async with _borrow(session) as client:
        with pytest.raises(ToolError, match=message):
            await client.call_tool("port_graph", {"hostname": "sw1", "ifname": "Po99"})
    assert len(requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("args", "expected_url"),
    [
        ({"query": "10.0.0.1"}, "/api/v0/resources/ip/arp/10.0.0.1"),
        ({"query": "10.0.0.0/24"}, "/api/v0/resources/ip/arp/10.0.0.0/24"),
        (
            {"query": "all", "device": "core1"},
            "/api/v0/resources/ip/arp/all?device=core1",
        ),
        (
            {"query": " ALL ", "device": "core1"},
            "/api/v0/resources/ip/arp/all?device=core1",
        ),
        (
            {"query": "10.0.0.0/255.255.255.0"},
            "/api/v0/resources/ip/arp/10.0.0.0/24",
        ),
        (
            {"query": "00:11:22:33:44:55"},
            "/api/v0/resources/ip/arp/00%3A11%3A22%3A33%3A44%3A55",
        ),
        # The network address is sent, matching what LibreNMS looks up.
        ({"query": "10.0.0.5/24"}, "/api/v0/resources/ip/arp/10.0.0.0/24"),
    ],
)
async def test_arp_search_routes_cidr_and_device(server, args, expected_url):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("arp_search", args)
    # The ARP request comes first; a given device is only checked after it.
    assert requests[0].url.raw_path.decode() == expected_url


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query",
    [
        "10.0.0.0/../x",
        "10.0.0.0/\u00b2",
        "10.0.0.0/\u0662\u0664",
        "10.0.0.0/999",
        "10.0.0.0/",
        "10.0.0.0/64",
    ],
)
async def test_arp_search_rejects_bad_cidr_prefix(server, query):
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool("arp_search", {"query": query})
    assert "Invalid CIDR notation" in str(result.data)
    assert requests == []


@pytest.mark.asyncio
async def test_log_tools_count_the_logs_list(server):
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.startswith("/api/v0/devices/"):
            return _librenms_default(request)
        return httpx2.Response(
            200, json={"status": "ok", "a_other": [1, 2, 3], "logs": [{"id": 1}]}
        )

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "logs_syslog", {"hostname": "core1", "limit": 5, "sortorder": "DESC"}
        )
    assert result.data["count"] == 1
    assert dict(requests[-1].url.params) == {
        "start": "0",
        "limit": "5",
        "sortorder": "DESC",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["logs_eventlog", "logs_syslog", "logs_alertlog"])
@pytest.mark.parametrize("args", [{}, {"hostname": ""}])
async def test_log_tools_without_hostname_list_all_devices(server, tool, args):
    """The hostname segment is optional in LibreNMS and means all devices."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool(tool, args)
    log_type = tool.removeprefix("logs_")
    assert requests[0].url.path == f"/api/v0/logs/{log_type}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("query", "expected_url"),
    [
        (None, "/api/v0/ports"),
        ({"columns": "port_id"}, "/api/v0/ports?columns=port_id"),
        ({"device_id": ""}, "/api/v0/ports"),
        # LibreNMS's ports endpoint ignores device_id, so the filter is routed.
        ({"device_id": 1}, "/api/v0/devices/1/ports?columns=port_id%2CifName"),
        (
            {"device_id": "sw1", "columns": "port_id,ifName"},
            "/api/v0/devices/sw1/ports?columns=port_id%2CifName",
        ),
    ],
)
async def test_ports_list_routes_device_filter(server, query, expected_url):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("ports_list", {"query": query})
    assert requests[0].url.raw_path.decode() == expected_url


@pytest.mark.asyncio
async def test_arp_search_rejects_device_without_all(server):
    """Dropping the filter would pass off every device's entries as one's."""
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool(
            "arp_search", {"query": "10.0.0.5", "device": "core-sw1"}
        )
    assert "only be used with query" in str(result.data)
    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("args", [{"query": "all"}, {"query": " ALL ", "device": "  "}])
async def test_arp_search_rejects_all_without_device(server, args):
    """LibreNMS answers "all" without a device with an empty list."""
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool("arp_search", args)
    assert result.data == {
        "status": "error",
        "message": 'Query "all" requires the device parameter',
    }
    assert requests == []


def _fallback_handler(failure: httpx2.Response, ifname: str):
    """Fail the per-port graph, list one port, and render the port-group graph."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if "/ports/" in path:
            return failure
        if path.endswith("/ports"):
            return httpx2.Response(
                200, json={"status": "ok", "ports": [{"port_id": 9, "ifName": ifname}]}
            )
        return httpx2.Response(
            200, content=SVG, headers={"content-type": "image/svg+xml"}
        )

    return handler


@pytest.mark.asyncio
@pytest.mark.parametrize("graph_type", ["Bits", " bits "])
async def test_port_graph_fallback_ignores_graph_type_case(server, graph_type):
    session, requests, set_handler = server
    set_handler(
        _fallback_handler(
            httpx2.Response(500, json={"message": "Graph type '' invalid"}), "Po1"
        )
    )
    async with _borrow(session) as client:
        await client.call_tool(
            "port_graph", {"hostname": "sw1", "ifname": "Po1", "graph_type": graph_type}
        )
    assert requests[-1].url.path == "/api/v0/portgroups/multiport/bits/9"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("graph_type", "expected"),
    [
        ("bits", "port_bits"),
        (" Errors ", "port_errors"),
        ("upkts", "port_upkts"),
        ("port_nupkts", "port_nupkts"),
    ],
)
async def test_port_graph_sends_librenms_graph_names(server, graph_type, expected):
    """LibreNMS answers a bare 'bits' with a 500; it wants 'port_bits'."""
    session, requests, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(
            200, content=SVG, headers={"content-type": "image/svg+xml"}
        )
    )
    async with _borrow(session) as client:
        await client.call_tool(
            "port_graph",
            {"hostname": "sw1", "ifname": "Te2/7", "graph_type": graph_type},
        )
    assert [r.url.raw_path.decode().split("?")[0] for r in requests] == [
        f"/api/v0/devices/sw1/ports/Te2%2F7/{expected}"
    ]


@pytest.mark.asyncio
async def test_port_graph_reports_both_errors_when_fallback_fails(server):
    """The first failure (a wrong URL, an SSO proxy) must not be hidden."""
    session, _, set_handler = server
    set_handler(lambda _r: httpx2.Response(404, text="<html>Wrong path</html>"))
    async with _borrow(session) as client:
        with pytest.raises(ToolError) as exc:
            await client.call_tool("port_graph", {"hostname": "sw1", "ifname": "Po1"})
    message = str(exc.value)
    assert "HTTP 404 for GET devices/sw1/ports/Po1/port_bits" in message
    assert "lookup by port ID also failed" in message


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "by_name",
    [
        # Apache rejecting the encoded slash.
        httpx2.Response(404, text="<html>Not Found</html>"),
        # LibreNMS after a proxy decoded %2F into an extra segment.
        httpx2.Response(500, json={"message": "Server Error"}),
    ],
)
async def test_device_ports_get_falls_back_to_port_id(server, by_name):
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.startswith("/api/v0/devices/sw1/ports/"):
            return by_name
        if path == "/api/v0/devices/sw1/ports":
            return httpx2.Response(
                200,
                json={"status": "ok", "ports": [{"port_id": 9, "ifName": "Te2/7"}]},
            )
        return httpx2.Response(
            200, json={"status": "ok", "port": [{"port_id": 9, "ifName": "Te2/7"}]}
        )

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "sw1", "ifname": "Te2/7"}
        )
    assert requests[-1].url.path == "/api/v0/ports/9"
    # Same shape as the by-name route: one port object, not a list.
    assert result.data["port"] == {"port_id": 9, "ifName": "Te2/7"}


@pytest.mark.asyncio
async def test_device_ports_get_keeps_librenms_answers_for_plain_names(server):
    session, requests, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(
            404, json={"status": "error", "message": "Device sw9 not found"}
        )
    )
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "sw9", "ifname": "Po1"}
        )
    assert result.data["message"] == "Device sw9 not found"
    assert len(requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["2001:db8::/64", "2001:db8::1", "fe80::1"])
async def test_arp_search_rejects_ipv6(server, query):
    """LibreNMS ARP data is IPv4-only; an empty list would read as no neighbours."""
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool("arp_search", {"query": query})
    assert "IPv4-only" in str(result.data)
    assert requests == []


@pytest.mark.asyncio
async def test_port_graph_falls_back_on_gateway_json_404(server):
    """A gateway's JSON 404 is not a LibreNMS answer, so it is retried."""
    session, requests, set_handler = server
    set_handler(
        _fallback_handler(
            httpx2.Response(404, json={"message": "no Route matched"}), "Po1"
        )
    )
    async with _borrow(session) as client:
        await client.call_tool("port_graph", {"hostname": "sw1", "ifname": "Po1"})
    assert requests[-1].url.path == "/api/v0/portgroups/multiport/bits/9"


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [401, 403])
async def test_device_ports_get_never_retries_auth_errors(server, status):
    """An expired token on 'Te2/7' must cost one request, not three."""
    session, requests, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(status, json={"message": "Unauthenticated."})
    )
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "sw1", "ifname": "Te2/7"}
        )
    assert result.data == {"status": "error", "message": "Unauthenticated."}
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_device_ports_get_reports_both_errors_when_fallback_fails(server):
    session, _, set_handler = server
    set_handler(lambda _r: httpx2.Response(404, text="<html>Wrong path</html>"))
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "sw1", "ifname": "Po1"}
        )
    error = result.data["message"]
    assert "HTTP 404 for GET devices/sw1/ports/Po1:" in error
    assert "lookup by port ID also failed" in error


@pytest.mark.asyncio
async def test_device_ports_get_reports_by_id_errors_instead_of_success(server):
    """A 403 from ports/{id} must not come back as if the fallback worked."""
    session, _, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.startswith("/api/v0/devices/sw1/ports/"):
            return httpx2.Response(404, text="<html>Not Found</html>")
        if path == "/api/v0/devices/sw1/ports":
            return httpx2.Response(
                200,
                json={"status": "ok", "ports": [{"port_id": 9, "ifName": "Te2/7"}]},
            )
        return httpx2.Response(403, json={"message": "Forbidden"})

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "sw1", "ifname": "Te2/7"}
        )
    error = result.data["message"]
    assert "AllowEncodedSlashes" in error
    assert "lookup by port ID also failed" in error
    assert "HTTP 403 for GET ports/9: Forbidden" in error


@pytest.mark.asyncio
@pytest.mark.parametrize("graph_type", ["", "   ", "port_"])
async def test_port_graph_rejects_blank_graph_type(server, graph_type):
    session, requests, _ = server
    async with _borrow(session) as client:
        with pytest.raises(ToolError, match="graph_type is required"):
            await client.call_tool(
                "port_graph",
                {"hostname": "sw1", "ifname": "Po1", "graph_type": graph_type},
            )
    assert requests == []


@pytest.mark.asyncio
async def test_arp_search_treats_blank_device_as_unset(server):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("arp_search", {"query": "10.0.0.1", "device": "  "})
        await client.call_tool("arp_search", {"query": "all", "device": " sw1 "})
    # device is a query parameter, which LibreNMS trims; the device check (made
    # because the default answer has no entries) must
    # use the same trimmed value or it would reject what the filter accepts.
    assert [r.url.raw_path.decode() for r in requests] == [
        "/api/v0/resources/ip/arp/10.0.0.1",
        "/api/v0/resources/ip/arp/all?device=sw1",
        "/api/v0/devices/sw1",
    ]


@pytest.mark.asyncio
async def test_device_ports_get_falls_back_on_proxy_400(server):
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.startswith("/api/v0/devices/sw1/ports/"):
            return httpx2.Response(400, text="Bad Request")
        if path == "/api/v0/devices/sw1/ports":
            return httpx2.Response(
                200,
                json={"status": "ok", "ports": [{"port_id": 9, "ifName": "Te2/7"}]},
            )
        return httpx2.Response(
            200, json={"status": "ok", "port": [{"port_id": 9, "ifName": "Te2/7"}]}
        )

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "sw1", "ifname": "Te2/7"}
        )
    assert requests[-1].url.path == "/api/v0/ports/9"
    assert result.data["port"]["port_id"] == 9


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("search", "expected"),
    [
        ("Te2/7", "/api/v0/ports/search/ifAlias%2CifDescr%2CifName/Te2%2F7"),
        ("mgmt0", "/api/v0/ports/search/mgmt0"),
        # LibreNMS treats a search of "0" as empty; keep the one-part form.
        ("0", "/api/v0/ports/search/0"),
    ],
)
async def test_ports_search_names_fields_only_for_slashes(server, search, expected):
    """LibreNMS decodes %2F; a lone 'Te2/7' would be read as field 'Te2'."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("ports_search", {"search": search})
    assert [r.url.raw_path.decode() for r in requests] == [expected]


@pytest.mark.asyncio
async def test_ports_search_field_rejects_zero(server):
    """LibreNMS would search ifAlias/ifDescr/ifName for the field name."""
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool(
            "ports_search_field", {"field": "ifVlan", "search": "0"}
        )
    assert result.data["status"] == "error"
    assert 'cannot search ports for "0"' in result.data["message"]
    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("search", ["00", "10"])
async def test_ports_search_field_sends_other_numbers(server, search):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool(
            "ports_search_field", {"field": "ifVlan", "search": search}
        )
    assert [r.url.raw_path.decode() for r in requests] == [
        f"/api/v0/ports/search/ifVlan/{search}"
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["logs_eventlog", "logs_syslog", "logs_alertlog"])
async def test_log_tools_reject_unknown_hostnames(server, tool):
    """LibreNMS answers an unknown hostname with every device's logs."""
    session, requests, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(
            404,
            json={
                "status": "error",
                "message": "Device core-sw1.invalid does not exist",
            },
        )
    )
    async with _borrow(session) as client:
        result = await client.call_tool(tool, {"hostname": "core-sw1.invalid"})
    assert result.data["message"] == "Device core-sw1.invalid does not exist"
    assert [r.url.path for r in requests] == ["/api/v0/devices/core-sw1.invalid"]


@pytest.mark.asyncio
async def test_log_tools_check_the_device_then_fetch_its_logs(server):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("logs_eventlog", {"hostname": "core1"})
    assert [r.url.path for r in requests] == [
        "/api/v0/devices/core1",
        "/api/v0/logs/eventlog/core1",
    ]


@pytest.mark.asyncio
async def test_arp_search_rejects_unknown_devices(server):
    """An unknown device must not read as 'no ARP neighbours'."""
    session, requests, set_handler = server
    set_handler(_unknown_device_without_data("arp"))
    async with _borrow(session) as client:
        result = await client.call_tool(
            "arp_search", {"query": "all", "device": "typo"}
        )
    assert result.data["message"] == "Device typo does not exist"
    assert [r.url.path for r in requests] == [
        "/api/v0/resources/ip/arp/all",
        "/api/v0/devices/typo",
    ]


@pytest.mark.asyncio
async def test_bgp_sessions_rejects_unknown_devices(server):
    """LibreNMS drops an unresolvable hostname filter and lists every session."""
    session, requests, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(
            404, json={"status": "error", "message": "Device typo-rtr1 does not exist"}
        )
    )
    async with _borrow(session) as client:
        result = await client.call_tool("bgp_sessions", {"hostname": "typo-rtr1"})
    assert result.data["message"] == "Device typo-rtr1 does not exist"
    assert [r.url.path for r in requests] == ["/api/v0/devices/typo-rtr1"]


@pytest.mark.asyncio
async def test_bgp_sessions_checks_the_device_then_filters(server):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("bgp_sessions", {"hostname": "core1"})
    assert [r.url.raw_path.decode() for r in requests] == [
        "/api/v0/devices/core1",
        "/api/v0/bgp?hostname=core1",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("args", [{}, {"hostname": "  "}])
async def test_bgp_sessions_without_hostname_lists_everything(server, args):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("bgp_sessions", args)
    assert [r.url.raw_path.decode() for r in requests] == ["/api/v0/bgp"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("search", "hint"),
    [
        ("10.0.0.0/24", "e.g. '10.0.0.0'"),
        ("/24", "e.g. '24'"),
        ("/", None),
    ],
)
async def test_oxidized_search_explains_slashes_instead_of_failing(
    server, search, hint
):
    """LibreNMS's search route cannot take '/'; it splits into extra segments."""
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool("oxidized_config_search", {"search": search})
    assert result.data["status"] == "error"
    error = result.data["message"]
    assert "cannot search Oxidized configs" in error
    if hint:
        assert hint in error
    else:
        assert "e.g." not in error
    assert requests == []


@pytest.mark.asyncio
async def test_oxidized_search_without_slash_is_sent(server):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("oxidized_config_search", {"search": "ip route 0.0.0.0"})
    assert [r.url.raw_path.decode() for r in requests] == [
        "/api/v0/oxidized/config/search/ip%20route%200.0.0.0"
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args", "expected"),
    [
        ("logs_eventlog", {"hostname": "   "}, ["/api/v0/logs/eventlog"]),
        ("bgp_sessions", {"hostname": "   "}, ["/api/v0/bgp"]),
    ],
)
async def test_blank_filters_mean_no_filter(server, tool, args, expected):
    """One rule for every optional filter: blank is unset, no device check."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool(tool, args)
    assert [r.url.raw_path.decode().split("?")[0] for r in requests] == expected


@pytest.mark.asyncio
async def test_bgp_sessions_trims_the_hostname_like_librenms(server):
    """?hostname= ' core1 ' filters on 'core1' in LibreNMS; check that device."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("bgp_sessions", {"hostname": " core1 "})
    assert [r.url.raw_path.decode() for r in requests] == [
        "/api/v0/devices/core1",
        "/api/v0/bgp?hostname=core1",
    ]


@pytest.mark.asyncio
async def test_device_check_reports_non_librenms_answers(server):
    """A gateway answering 200 with a list must not fail on .get()."""
    session, requests, set_handler = server
    set_handler(lambda _r: httpx2.Response(200, json=["not", "a", "device"]))
    async with _borrow(session) as client:
        result = await client.call_tool("bgp_sessions", {"hostname": "core1"})
    assert result.data["status"] == "error"
    assert (
        "Unexpected response when looking up device 'core1'" in result.data["message"]
    )
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_services_are_paginated_individually(server):
    """LibreNMS nests services one level deep: {"services": [[...]]}."""
    session, _, set_handler = server
    services = [{"service_id": i} for i in range(1, 6)]
    set_handler(
        lambda _r: httpx2.Response(200, json={"status": "ok", "services": [services]})
    )
    async with _borrow(session) as client:
        result = await client.call_tool("services_list", {"limit": 2, "offset": 1})
    assert result.data["services"] == [{"service_id": 2}, {"service_id": 3}]
    assert (result.data["count"], result.data["total"]) == (2, 5)


@pytest.mark.asyncio
async def test_device_check_fails_closed_on_non_librenms_answers(server):
    """An SSO proxy's 200 {"message": ...} must not count as 'device exists'."""
    session, requests, set_handler = server
    set_handler(lambda _r: httpx2.Response(200, json={"message": "login required"}))
    async with _borrow(session) as client:
        result = await client.call_tool("logs_eventlog", {"hostname": "core1"})
    assert result.data["status"] == "error"
    assert (
        "Unexpected response when looking up device 'core1'" in result.data["message"]
    )
    assert [r.url.path for r in requests] == ["/api/v0/devices/core1"]


@pytest.mark.asyncio
async def test_oxidized_list_rejects_unknown_devices(server):
    """LibreNMS answers an unknown hostname with [], i.e. 'not backed up'."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/typo":
            return _unknown_device(request)
        return httpx2.Response(200, json=[])

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("oxidized_list", {"hostname": "typo"})
    assert result.data["message"] == "Device typo does not exist"
    assert [r.url.path for r in requests] == [
        "/api/v0/oxidized/typo",
        "/api/v0/devices/typo",
    ]


@pytest.mark.asyncio
async def test_oxidized_list_with_entries_needs_no_device_lookup(server):
    """A device the endpoint returns exists; a failing lookup must not matter."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.startswith("/api/v0/devices/"):
            return httpx2.Response(200, json={"message": "login required"})
        return httpx2.Response(200, json=[{"hostname": "core1", "os": "nxos"}])

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("oxidized_list", {"hostname": "core1"})
        await client.call_tool("oxidized_list", {})
    assert result.data["devices"] == [{"hostname": "core1", "os": "nxos"}]
    assert [r.url.path for r in requests] == [
        "/api/v0/oxidized/core1",
        "/api/v0/oxidized",
    ]


@pytest.mark.asyncio
async def test_oxidized_list_keeps_an_empty_answer_for_a_known_device(server):
    """A disabled or ignored device exists but is not backed up."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.startswith("/api/v0/devices/"):
            return _librenms_default(request)
        return httpx2.Response(200, json=[])

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("oxidized_list", {"hostname": "core1"})
    assert result.data["devices"] == []
    assert [r.url.path for r in requests] == [
        "/api/v0/oxidized/core1",
        "/api/v0/devices/core1",
    ]


@pytest.mark.asyncio
async def test_oxidized_list_translates_a_device_id_to_its_hostname(server):
    """Oxidized filters on hostname; an ID would otherwise give an empty list."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/1":
            return httpx2.Response(
                200,
                json={
                    "status": "ok",
                    "devices": [{"device_id": 1, "hostname": "core1"}],
                },
            )
        if request.url.path == "/api/v0/oxidized/1":
            return httpx2.Response(200, json=[])
        return httpx2.Response(200, json=[{"hostname": "core1", "os": "nxos"}])

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("oxidized_list", {"hostname": "1"})
    assert [r.url.path for r in requests] == [
        "/api/v0/oxidized/1",
        "/api/v0/devices/1",
        "/api/v0/oxidized/core1",
    ]
    assert result.data["devices"] == [{"hostname": "core1", "os": "nxos"}]


@pytest.mark.asyncio
async def test_inventory_flat_rejects_unknown_devices(server):
    """inventory/{host}/all answers an unknown device with an empty list."""
    session, requests, set_handler = server
    set_handler(_unknown_device_without_data("inventory"))
    async with _borrow(session) as client:
        result = await client.call_tool("inventory_device_flat", {"hostname": "typo"})
    assert result.data["message"] == "Device typo does not exist"
    assert [r.url.path for r in requests] == [
        "/api/v0/inventory/typo/all",
        "/api/v0/devices/typo",
    ]


@pytest.mark.asyncio
async def test_oxidized_slash_hint_is_trimmed(server):
    session, _, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool(
            "oxidized_config_search", {"search": " 10.0.0.0 /24"}
        )
    assert "e.g. '10.0.0.0'" in result.data["message"]


@pytest.mark.asyncio
async def test_inventory_rejects_unknown_devices(server):
    """inventory/{host} answers an unknown device with an empty list too."""
    session, requests, set_handler = server
    set_handler(_unknown_device_without_data("inventory"))
    async with _borrow(session) as client:
        result = await client.call_tool("inventory_device", {"hostname": "typo"})
    assert result.data["message"] == "Device typo does not exist"
    assert [r.url.path for r in requests] == [
        "/api/v0/inventory/typo",
        "/api/v0/devices/typo",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("bill_graph", {"bill_id": 1, "graph_type": "day"}),
        ("bill_graph_data", {"bill_id": 1, "graph_type": "hour"}),
        (
            "bill_history_graph",
            {"bill_id": 1, "history_id": 2, "graph_type": "monthly"},
        ),
        (
            "bill_history_graph_data",
            {"bill_id": 1, "history_id": 2, "graph_type": "monthly"},
        ),
    ],
)
async def test_bill_graph_types_are_limited_to_what_librenms_supports(
    server, tool, args
):
    """Current periods take bits/monthly, history bits/day/hour; others fail."""
    session, requests, _ = server
    async with _borrow(session) as client:
        with pytest.raises(ToolError, match="graph_type"):
            await client.call_tool(tool, args)
    assert requests == []


@pytest.mark.asyncio
async def test_device_ports_get_reports_a_missing_port(server):
    """LibreNMS answers a missing port with status ok and an empty record."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/sw1":
            return httpx2.Response(
                200, json={"status": "ok", "devices": [{"device_id": 1}]}
            )
        return httpx2.Response(200, json={"status": "ok", "port": {"in_rate": "0 bps"}})

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "sw1", "ifname": "Po99"}
        )
    assert result.data == {
        "status": "error",
        "message": "No port named 'Po99' on device 'sw1'",
    }
    assert [r.url.path for r in requests] == [
        "/api/v0/devices/sw1/ports/Po99",
        "/api/v0/devices/sw1",
    ]


@pytest.mark.asyncio
async def test_device_ports_get_reports_a_missing_device(server):
    session, _, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/typo":
            return httpx2.Response(
                404, json={"status": "error", "message": "Device typo does not exist"}
            )
        return httpx2.Response(200, json={"status": "ok", "port": {"in_rate": "0 bps"}})

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "typo", "ifname": "Po1"}
        )
    assert result.data["message"] == "Device typo does not exist"


@pytest.mark.asyncio
async def test_device_ports_get_found_port_costs_one_request(server):
    session, requests, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(
            200, json={"status": "ok", "port": {"port_id": 7, "ifName": "Po1"}}
        )
    )
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "sw1", "ifname": "Po1"}
        )
    assert result.data["port"]["port_id"] == 7
    assert len(requests) == 1


def _unknown_device(_request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(
        404, json={"status": "error", "message": "Device typo does not exist"}
    )


def _unknown_device_without_data(key: str):
    """Answer like LibreNMS for device 'typo', which does not exist.

    The device lookup fails; data endpoints answer with an empty list under
    key, as LibreNMS does for a device it cannot resolve.
    """

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/typo":
            return _unknown_device(request)
        return httpx2.Response(200, json={"status": "ok", key: []})

    return handler


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args", "key", "path"),
    [
        (
            "device_availability",
            {},
            "availability",
            "/api/v0/devices/typo/availability",
        ),
        ("device_outages", {}, "outages", "/api/v0/devices/typo/outages"),
        ("device_ports", {}, "ports", "/api/v0/devices/typo/ports"),
        (
            "device_port_stack",
            {},
            "mappings",
            "/api/v0/devices/typo/port_stack",
        ),
        ("health_list", {}, "graphs", "/api/v0/devices/typo/health"),
        (
            "health_by_type",
            {"type": "device_state"},
            "graphs",
            "/api/v0/devices/typo/health/device_state",
        ),
        (
            "health_sensor_get",
            {"type": "device_state", "sensor_id": 1},
            "graphs",
            "/api/v0/devices/typo/health/device_state/1",
        ),
        ("port_security_device", {}, "port", "/api/v0/port_security/device/typo"),
        ("services_for_device", {}, "services", "/api/v0/services/typo"),
    ],
)
async def test_device_scoped_tools_reject_unknown_devices(
    server, tool, args, key, path
):
    """Each answers an unknown device with no data; only then is it looked up."""
    session, requests, set_handler = server
    set_handler(_unknown_device_without_data(key))
    async with _borrow(session) as client:
        result = await client.call_tool(tool, {"hostname": "typo", **args})
    assert result.data["message"] == "Device typo does not exist"
    assert [r.url.path for r in requests] == [path, "/api/v0/devices/typo"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args", "key"),
    [
        ("device_outages", {}, "outages"),
        ("device_ports", {}, "ports"),
        ("device_port_stack", {}, "mappings"),
        ("health_list", {}, "graphs"),
        ("inventory_device", {}, "inventory"),
        ("port_security_device", {}, "port"),
        ("services_for_device", {}, "services"),
    ],
)
async def test_device_scoped_tools_with_data_cost_one_request(server, tool, args, key):
    """Data proves the device exists, so there is no separate lookup."""
    session, requests, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(200, json={"status": "ok", key: [{"id": 1}]})
    )
    async with _borrow(session) as client:
        result = await client.call_tool(tool, {"hostname": "sw1", **args})
    assert result.data.get("status") != "error"
    assert len(requests) == 1


# devices/{hostname}/graphs lists these for any device ID, even an unknown one.
_ALWAYS_LISTED = [
    {"desc": "Poller Time", "name": "device_poller_perf"},
    {"desc": "Ping Response", "name": "device_icmp_perf"},
]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "always_listed",
    [
        _ALWAYS_LISTED,
        # Releases before 25.1 name the ping graph device_ping_perf.
        [
            {"desc": "Poller Time", "name": "device_poller_perf"},
            {"desc": "Ping Response", "name": "device_ping_perf"},
        ],
    ],
)
async def test_device_graphs_list_rejects_unknown_devices(server, always_listed):
    """The two graphs LibreNMS always lists must not pass for a real device."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/typo":
            return _unknown_device(request)
        return httpx2.Response(200, json={"status": "ok", "graphs": always_listed})

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("device_graphs_list", {"hostname": "typo"})
    assert result.data["message"] == "Device typo does not exist"
    assert [r.url.path for r in requests] == [
        "/api/v0/devices/typo/graphs",
        "/api/v0/devices/typo",
    ]


@pytest.mark.asyncio
async def test_device_graphs_list_with_device_graphs_costs_one_request(server):
    session, requests, set_handler = server
    graphs = [*_ALWAYS_LISTED, {"desc": "System Uptime", "name": "device_uptime"}]
    set_handler(
        lambda _r: httpx2.Response(200, json={"status": "ok", "graphs": graphs})
    )
    async with _borrow(session) as client:
        result = await client.call_tool("device_graphs_list", {"hostname": "sw1"})
    assert result.data["graphs"] == graphs
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_device_links_checks_the_device_first(server):
    """device_links drops the filter and lists every device's links."""
    session, requests, set_handler = server
    set_handler(_unknown_device)
    async with _borrow(session) as client:
        result = await client.call_tool("device_links", {"hostname": "typo"})
    assert result.data["message"] == "Device typo does not exist"
    assert [r.url.path for r in requests] == ["/api/v0/devices/typo"]


@pytest.mark.asyncio
async def test_service_add_defaults_ip_to_the_device_hostname(server):
    """LibreNMS 500s without "ip"; for an empty one it stores the poller target."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool(
            "service_add", {"hostname": "1", "payload": {"type": "icmp"}}
        )
        await client.call_tool(
            "service_add",
            {"hostname": "1", "payload": {"type": "icmp", "ip": "192.0.2.9"}},
        )
    posts = [json.loads(r.content) for r in requests if r.method == "POST"]
    assert posts == [{"type": "icmp", "ip": ""}, {"type": "icmp", "ip": "192.0.2.9"}]
    # The device is confirmed before every add: add_service_for_host does not
    # check it, explicit ip or not.
    assert [r.method for r in requests] == ["GET", "POST", "GET", "POST"]


@pytest.mark.asyncio
async def test_service_add_rejects_unknown_devices(server):
    """add_service_for_host does not check the device exists."""
    session, requests, set_handler = server
    set_handler(_unknown_device)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "service_add", {"hostname": "typo", "payload": {"type": "icmp"}}
        )
    assert result.data["message"] == "Device typo does not exist"
    assert [r.method for r in requests] == ["GET"]


@pytest.mark.asyncio
async def test_alert_get_by_id_looks_in_every_state(server):
    """alerts/{id} only searches active alerts unless a state is given."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("alert_get_by_id", {"alert_id": 42})
    assert requests[0].url.path == "/api/v0/alerts/42"
    states = requests[0].url.params["state"].split(",")
    # Every state LibreNMS defines today, plus room for ones it adds later.
    assert {"0", "1", "2", "3", "4", "5"} < set(states)


@pytest.mark.asyncio
async def test_bill_get_with_a_period_keeps_an_empty_answer(server):
    """With a period LibreNMS joins the history; empty means no data, not no bill."""
    session, requests, set_handler = server
    body = {"status": "ok", "bills": [], "count": 0}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.params.get("period"):
            return httpx2.Response(200, json=body)
        return httpx2.Response(
            200, json={"status": "ok", "bills": [{"bill_id": 7}], "count": 1}
        )

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "bill_get", {"bill_id": 7, "period": "previous"}
        )
    assert result.data == body
    # The plain lookup confirms the bill exists.
    assert [dict(r.url.params) for r in requests] == [{"period": "previous"}, {}]


@pytest.mark.asyncio
async def test_bill_get_reports_a_failed_existence_check(server):
    """A failed plain lookup proves nothing; it must not pass as 'no data'."""
    session, _, set_handler = server
    denied = {"status": "error", "message": "Denied"}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.params.get("period"):
            return httpx2.Response(200, json={"status": "ok", "bills": []})
        return httpx2.Response(403, json=denied)

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "bill_get", {"bill_id": 7, "period": "previous"}
        )
    assert result.data == denied


@pytest.mark.asyncio
async def test_bill_get_reports_a_missing_bill(server):
    session, requests, set_handler = server
    body = {"status": "ok", "bills": [], "count": 0}
    set_handler(lambda _r: httpx2.Response(200, json=body))
    async with _borrow(session) as client:
        with_period = await client.call_tool(
            "bill_get", {"bill_id": 7, "period": "previous"}
        )
        plain = await client.call_tool("bill_get", {"bill_id": 7})
        # LibreNMS acts on "previous" alone; any other period is a plain lookup.
        other_period = await client.call_tool(
            "bill_get", {"bill_id": 7, "period": "current"}
        )
    not_found = {"status": "error", "message": "Bill 7 does not exist"}
    assert with_period.data == not_found
    assert plain.data == not_found
    assert other_period.data == not_found
    assert len(requests) == 4


@pytest.mark.asyncio
async def test_health_sensor_get_reports_a_missing_sensor(server):
    """With the device confirmed, an empty answer means no such sensor."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/core1":
            return _librenms_default(request)
        return httpx2.Response(200, json={"status": "ok", "graphs": []})

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "health_sensor_get",
            {"hostname": "core1", "type": "temperature", "sensor_id": 999},
        )
    assert result.data == {
        "status": "error",
        "message": "Sensor 999 (temperature) does not exist on core1",
    }
    assert len(requests) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("sensor_device_id", "unknown_device"), [(2, False), (1, True)]
)
async def test_health_sensor_get_checks_the_sensor_device(
    server, sensor_device_id, unknown_device
):
    """LibreNMS finds the sensor by ID alone; it must belong to the device."""
    session, _, set_handler = server
    sensor = {"sensor_id": 5, "device_id": sensor_device_id}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/typo":
            return _unknown_device(request)
        if request.url.path == "/api/v0/devices/core1":
            return _librenms_default(request)
        return httpx2.Response(200, json={"status": "ok", "graphs": [sensor]})

    set_handler(handler)
    hostname = "typo" if unknown_device else "core1"
    async with _borrow(session) as client:
        result = await client.call_tool(
            "health_sensor_get",
            {"hostname": hostname, "type": "temperature", "sensor_id": 5},
        )
    if unknown_device:
        assert result.data["message"] == "Device typo does not exist"
    else:
        assert result.data == {
            "status": "error",
            "message": "Sensor 5 (temperature) does not exist on core1",
        }


@pytest.mark.asyncio
async def test_health_sensor_get_returns_the_device_sensor(server):
    session, _, set_handler = server
    body = {"status": "ok", "graphs": [{"sensor_id": 5, "device_id": 1}]}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/core1":
            return _librenms_default(request)
        return httpx2.Response(200, json=body)

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "health_sensor_get",
            {"hostname": "core1", "type": "temperature", "sensor_id": 5},
        )
    assert result.data == body


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("type", "row", "found"),
    [
        # LibreNMS <= 25.1 returns sensor 5 whatever type the path names.
        ("temperature", {"sensor_class": "voltage"}, False),
        ("temperature", {"sensor_class": "temperature"}, True),
        # LibreNMS drops "device_" and compares classes case-insensitively.
        ("device_Temperature", {"sensor_class": "temperature"}, True),
        # Processor, storage and mempool rows carry no sensor_class.
        ("processor", {"processor_id": 5}, True),
    ],
)
async def test_health_sensor_get_checks_the_sensor_type(server, type, row, found):
    session, _, set_handler = server
    body = {"status": "ok", "graphs": [{"sensor_id": 5, "device_id": 1, **row}]}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devices/core1":
            return _librenms_default(request)
        return httpx2.Response(200, json=body)

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "health_sensor_get",
            {"hostname": "core1", "type": type, "sensor_id": 5},
        )
    if found:
        assert result.data == body
    else:
        assert result.data == {
            "status": "error",
            "message": f"Sensor 5 ({type}) does not exist on core1",
        }


@pytest.mark.asyncio
async def test_all_digit_group_ref_is_sent_when_the_list_is_denied(server):
    """LibreNMS checks permissions per group; listing them all may be denied."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/devicegroups":
            return httpx2.Response(403, json={"status": "error", "message": "Denied"})
        return httpx2.Response(200, json={"status": "ok", "devices": []})

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("devicegroup_devices", {"name": "7"})
    assert result.data["status"] == "ok"
    assert [r.url.path for r in requests] == [
        "/api/v0/devicegroups",
        "/api/v0/devicegroups/7",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ({}, ["/api/v0/poller_group"]),
        ({"poller_group": "all"}, ["/api/v0/poller_group"]),
        ({"poller_group": " ALL "}, ["/api/v0/poller_group"]),
        # An all-digit reference is checked against the group names first.
        ({"poller_group": "2"}, ["/api/v0/poller_group", "/api/v0/poller_group/2"]),
    ],
)
async def test_poller_group_get_lists_all_without_a_group(server, args, expected):
    """LibreNMS looks up 'all' as a group name; listing needs no segment."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("poller_group_get", args)
    assert [r.url.path for r in requests] == expected


@pytest.mark.asyncio
async def test_poller_group_get_refuses_id_zero(server):
    """LibreNMS reads "0" as no group and would answer with every group."""
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool("poller_group_get", {"poller_group": "0"})
    assert result.data["status"] == "error"
    assert "Poller group 0" in result.data["message"]
    # Only the name check ran; poller_group/0 was never requested.
    assert [r.url.path for r in requests] == ["/api/v0/poller_group"]


@pytest.mark.asyncio
async def test_poller_group_named_zero_goes_by_its_id(server):
    session, requests, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(
            200,
            json={
                "status": "ok",
                "get_poller_group": [{"id": 5, "group_name": "0"}],
            },
        )
    )
    async with _borrow(session) as client:
        await client.call_tool("poller_group_get", {"poller_group": "0"})
    assert requests[-1].url.path == "/api/v0/poller_group/5"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "extra", "method", "path"),
    [
        ("location_get", {}, "GET", "/api/v0/location/7"),
        ("location_edit", {"payload": {"lat": 1}}, "PATCH", "/api/v0/locations/7"),
    ],
)
async def test_location_names_with_a_slash_go_by_id(server, tool, extra, method, path):
    """A '/' in the name splits LibreNMS's route; the ID always works."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/resources/locations":
            return httpx2.Response(
                200,
                json={
                    "status": "ok",
                    "locations": [{"id": 7, "location": "DC1/Room 2"}],
                },
            )
        return httpx2.Response(200, json={"status": "ok"})

    set_handler(handler)
    async with _borrow(session) as client:
        await client.call_tool(tool, {"location": "DC1/Room 2", **extra})
    assert [(r.method, r.url.path) for r in requests][-1] == (method, path)


def _device_groups(*groups: tuple[int, str]):
    """Answer devicegroups with the given (id, name) groups, else status ok."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.method == "GET" and request.url.path == "/api/v0/devicegroups":
            return httpx2.Response(
                200,
                json={
                    "status": "ok",
                    "groups": [{"id": i, "name": n} for i, n in groups],
                },
            )
        return httpx2.Response(200, json={"status": "ok"})

    return handler


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("groups", "ref", "expected_path"),
    [
        # LibreNMS reads "2024" as an ID, so the group named so goes by its ID.
        ([(7, "2024")], "2024", "/api/v0/devicegroups/7"),
        # Nobody is named "7": it is the ID, as meant.
        ([(7, "core")], "7", "/api/v0/devicegroups/7"),
        # The name and the ID are the same group.
        ([(7, "7")], "7", "/api/v0/devicegroups/7"),
        # An unknown ID is left to LibreNMS to report.
        ([(7, "core")], "99", "/api/v0/devicegroups/99"),
    ],
)
async def test_all_digit_group_refs_go_to_the_meant_group(
    server, groups, ref, expected_path
):
    session, requests, set_handler = server
    set_handler(_device_groups(*groups))
    async with _borrow(session) as client:
        await client.call_tool("devicegroup_delete", {"name": ref})
    assert (requests[-1].method, requests[-1].url.path) == ("DELETE", expected_path)


@pytest.mark.asyncio
async def test_all_digit_group_ref_naming_another_group_is_refused(server):
    """ "2024" is group 7's name and group 2024's ID: deleting either is a guess."""
    session, requests, set_handler = server
    set_handler(_device_groups((7, "2024"), (2024, "core")))
    async with _borrow(session) as client:
        result = await client.call_tool("devicegroup_delete", {"name": "2024"})
    assert result.data["status"] == "error"
    assert "both the ID of device group 'core'" in result.data["message"]
    assert [r.method for r in requests] == ["GET"]


@pytest.mark.asyncio
async def test_all_digit_group_id_shared_by_several_names_points_to_its_name(server):
    """ "Use the ID" would loop: the caller already sent group 2024's ID."""
    session, requests, set_handler = server
    set_handler(_device_groups((2024, "core"), (1, "2024"), (2, "2024")))
    async with _borrow(session) as client:
        result = await client.call_tool("devicegroup_delete", {"name": "2024"})
    assert result.data["status"] == "error"
    assert "both the ID of device group 'core'" in result.data["message"]
    assert not result.data["message"].endswith("use the ID")
    assert [r.method for r in requests] == ["GET"]


@pytest.mark.asyncio
async def test_all_digit_group_id_among_its_namesakes_names_the_others(server):
    """Groups 5 and 9 are both named "5": "use the ID" would loop for group 5."""
    session, requests, set_handler = server
    set_handler(_device_groups((5, "5"), (9, "5")))
    async with _borrow(session) as client:
        result = await client.call_tool("devicegroup_delete", {"name": "5"})
    assert result.data["status"] == "error"
    assert "use ID 9 for the others" in result.data["message"]
    assert [r.method for r in requests] == ["GET"]


@pytest.mark.asyncio
async def test_all_digit_group_ref_with_leading_zeros_is_read_as_the_id(server):
    """LibreNMS reads "007" as ID 7, so a group named "007" conflicts with it."""
    session, requests, set_handler = server
    set_handler(_device_groups((7, "core"), (12, "007")))
    async with _borrow(session) as client:
        result = await client.call_tool("devicegroup_delete", {"name": "007"})
    assert result.data["status"] == "error"
    assert "both the ID of device group 'core'" in result.data["message"]
    assert [r.method for r in requests] == ["GET"]


@pytest.mark.asyncio
async def test_location_names_without_a_slash_need_no_lookup(server):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("location_get", {"location": "DC1"})
    assert [r.url.path for r in requests] == ["/api/v0/location/DC1"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args", "key", "message"),
    [
        ("alert_get_by_id", {"alert_id": 9}, "alerts", "Alert 9 does not exist"),
        ("alert_rule_get", {"rule_id": 9}, "rules", "Alert rule 9 does not exist"),
        (
            "alert_template_get",
            {"template_id": 9},
            "alert_templates",
            "Alert template 9 does not exist",
        ),
        ("bill_get", {"bill_id": 9}, "bills", "Bill 9 does not exist"),
        ("port_get", {"port_id": 9}, "port", "Port 9 does not exist"),
        ("port_counters", {"port_id": 9}, "port", "Port 9 does not exist"),
    ],
)
async def test_lookups_by_unknown_id_report_not_found(server, tool, args, key, message):
    """LibreNMS answers an unknown ID with status ok and an empty list."""
    session, _, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(200, json={"status": "ok", key: [], "count": 0})
    )
    async with _borrow(session) as client:
        result = await client.call_tool(tool, args)
    assert result.data == {"status": "error", "message": message}


@pytest.mark.asyncio
async def test_lookups_by_known_id_are_unchanged(server):
    session, _, set_handler = server
    body = {"status": "ok", "port": [{"port_id": 33}], "count": 1}
    set_handler(lambda _r: httpx2.Response(200, json=body))
    async with _borrow(session) as client:
        result = await client.call_tool("port_get", {"port_id": 33})
    assert result.data == body


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "message"),
    [
        ("alert_acknowledge", "No Alert by that ID"),
        ("alert_unmute", "No alert by that ID"),
    ],
)
async def test_alert_actions_on_unknown_alerts_are_errors(server, tool, message):
    """LibreNMS reports 'No alert by that ID' with status ok, like a success."""
    session, _, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(200, json={"status": "ok", "message": message})
    )
    async with _borrow(session) as client:
        result = await client.call_tool(tool, {"alert_id": 999})
    assert result.data == {"status": "error", "message": message}


@pytest.mark.asyncio
async def test_unknown_location_name_with_a_slash_is_reported(server):
    """Sent as a name it would split the route ('This API route doesn't exist')."""
    session, requests, set_handler = server
    set_handler(lambda _r: httpx2.Response(200, json={"status": "ok", "locations": []}))
    async with _borrow(session) as client:
        result = await client.call_tool("location_get", {"location": "DC9/Room 1"})
    assert result.data == {
        "status": "error",
        "message": "Location 'DC9/Room 1' does not exist",
    }
    assert [r.url.path for r in requests] == ["/api/v0/resources/locations"]


@pytest.mark.asyncio
async def test_location_delete_goes_by_id_for_names_with_a_slash(server):
    """del_location takes an ID too (ctype_digit -> where id); verified live."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/resources/locations":
            return httpx2.Response(
                200,
                json={
                    "status": "ok",
                    "locations": [{"id": 7, "location": "DC1/Room 2"}],
                },
            )
        return httpx2.Response(200, json={"status": "ok"})

    set_handler(handler)
    async with _borrow(session) as client:
        await client.call_tool("location_delete", {"location": "DC1/Room 2"})
    assert [(r.method, r.url.path) for r in requests] == [
        ("GET", "/api/v0/resources/locations"),
        ("DELETE", "/api/v0/locations/7"),
    ]


@pytest.mark.asyncio
async def test_location_lookup_failure_is_not_reported_as_missing(server):
    session, _, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(403, json={"status": "error", "message": "Denied"})
    )
    async with _borrow(session) as client:
        result = await client.call_tool("location_get", {"location": "DC1/Room 2"})
    assert result.data == {
        "status": "error",
        "message": "Could not look up location 'DC1/Room 2': Denied",
    }


@pytest.mark.asyncio
async def test_location_names_with_a_slash_match_case_insensitively(server):
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/v0/resources/locations":
            return httpx2.Response(
                200,
                json={
                    "status": "ok",
                    "locations": [{"id": 7, "location": "DC1/Room 2"}],
                },
            )
        return httpx2.Response(200, json={"status": "ok"})

    set_handler(handler)
    async with _borrow(session) as client:
        await client.call_tool("location_get", {"location": "dc1/room 2"})
    assert requests[-1].url.path == "/api/v0/location/7"


def _groups_handler(request: httpx2.Request) -> httpx2.Response:
    if request.url.path in ("/api/v0/devicegroups", "/api/v0/port_groups"):
        return httpx2.Response(
            200, json={"status": "ok", "groups": [{"id": 4, "name": "Site A/Core"}]}
        )
    return httpx2.Response(200, json={"status": "ok"})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "extra", "method", "path"),
    [
        ("devicegroup_devices", {}, "GET", "/api/v0/devicegroups/4"),
        (
            "devicegroup_update",
            {"payload": {"desc": "x"}},
            "PATCH",
            "/api/v0/devicegroups/4",
        ),
        ("devicegroup_delete", {}, "DELETE", "/api/v0/devicegroups/4"),
        (
            "devicegroup_add_devices",
            {"payload": {"devices": [1]}},
            "POST",
            "/api/v0/devicegroups/4/devices",
        ),
        (
            "devicegroup_remove_devices",
            {"payload": {"devices": [1]}},
            "DELETE",
            "/api/v0/devicegroups/4/devices",
        ),
        (
            "devicegroup_set_maintenance",
            {"payload": {"duration": "01:00"}},
            "POST",
            "/api/v0/devicegroups/4/maintenance",
        ),
        ("port_group_list_ports", {}, "GET", "/api/v0/port_groups/4"),
    ],
)
async def test_group_names_with_a_slash_go_by_id(server, tool, extra, method, path):
    """A '/' in the name splits LibreNMS's route; every group route takes the ID."""
    session, requests, set_handler = server
    set_handler(_groups_handler)
    async with _borrow(session) as client:
        await client.call_tool(tool, {"name": "Site A/Core", **extra})
    assert [(r.method, r.url.path) for r in requests][-1] == (method, path)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "label"),
    [("devicegroup_devices", "Device group"), ("port_group_list_ports", "Port group")],
)
async def test_unknown_group_name_with_a_slash_is_reported(server, tool, label):
    session, requests, set_handler = server
    set_handler(_groups_handler)
    async with _borrow(session) as client:
        result = await client.call_tool(tool, {"name": "Site B/Edge"})
    assert result.data == {
        "status": "error",
        "message": f"{label} 'Site B/Edge' does not exist",
    }
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_group_names_without_a_slash_need_no_lookup(server):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool("devicegroup_devices", {"name": "Core"})
    assert [r.url.path for r in requests] == ["/api/v0/devicegroups/Core"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("DC1/Pollers", ["/api/v0/poller_group", "/api/v0/poller_group/3"]),
        ("DC1", ["/api/v0/poller_group/DC1"]),
    ],
)
async def test_poller_group_names_with_a_slash_go_by_id(server, name, expected):
    """get_poller_group takes an ID too (ctype_digit -> find)."""
    session, requests, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(
            200,
            json={
                "status": "ok",
                "get_poller_group": [{"id": 3, "group_name": "DC1/Pollers"}],
            },
        )
    )
    async with _borrow(session) as client:
        await client.call_tool("poller_group_get", {"poller_group": name})
    assert [r.url.path for r in requests] == expected


@pytest.mark.asyncio
async def test_unknown_poller_group_name_with_a_slash_is_reported(server):
    session, _, set_handler = server
    set_handler(
        lambda _r: httpx2.Response(200, json={"status": "ok", "get_poller_group": []})
    )
    async with _borrow(session) as client:
        result = await client.call_tool(
            "poller_group_get", {"poller_group": "DC9/Pollers"}
        )
    assert result.data == {
        "status": "error",
        "message": "Poller group 'DC9/Pollers' does not exist",
    }


@pytest.mark.asyncio
async def test_service_add_with_an_ip_still_rejects_unknown_devices(server):
    """An explicit ip used to skip the check and could orphan a service."""
    session, requests, set_handler = server
    set_handler(_unknown_device)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "service_add",
            {"hostname": "999", "payload": {"type": "icmp", "ip": "10.0.0.1"}},
        )
    assert result.data["message"] == "Device typo does not exist"
    assert [r.method for r in requests] == ["GET"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body",
    [
        {"status": "ok"},
        {"status": "ok", "devices": []},
        {"message": "login required"},
    ],
)
async def test_device_check_requires_the_device_record(server, body):
    """Only LibreNMS's "ok" with the device record confirms a device."""
    session, requests, set_handler = server
    set_handler(lambda _r: httpx2.Response(200, json=body))
    async with _borrow(session) as client:
        result = await client.call_tool("logs_eventlog", {"hostname": "core1"})
    assert result.data["status"] == "error"
    assert (
        "Unexpected response when looking up device 'core1'" in result.data["message"]
    )
    assert [r.url.path for r in requests] == ["/api/v0/devices/core1"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("oxidized_config_search", {"search": "10.0.0.0/24"}),
        ("arp_search", {"query": "2001:db8::/64"}),
        ("arp_search", {"query": "10.0.0.0/99"}),
        ("arp_search", {"query": "10.0.0.1", "device": "core1"}),
    ],
)
async def test_local_validation_errors_use_the_librenms_shape(server, tool, args):
    """Callers check status == "error" for LibreNMS's and our own errors alike."""
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool(tool, args)
    assert result.data["status"] == "error"
    assert result.data["message"]
    assert "error" not in result.data
    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "key"),
    [("alert_rule_edit", "rule_id"), ("alert_template_edit", "template_id")],
)
# Full-width 5 and superscript 2 are digits to str.isdigit(), and strip()
# removes the no-break space and \x1c; PHP's is_numeric() rejects them. ' 5'
# would pass is_numeric(), but IDs are not stripped, so it is refused too.
@pytest.mark.parametrize(
    "value",
    [None, "", "abc", 0, -1, True, "\uff15", "\u00b2", "\u00a05", "\x1c5", " 5"],
)
async def test_alert_edit_requires_id(server, tool, key, value):
    """Without an ID LibreNMS adds a new object instead of editing one."""
    session, requests, _ = server
    payload = {"name": "Device Down"}
    if value is not None:
        payload[key] = value
    async with _borrow(session) as client:
        result = await client.call_tool(tool, {"payload": payload})
    assert result.data["status"] == "error"
    assert f"payload must include {key}" in result.data["message"]
    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "key", "path"),
    [
        ("alert_rule_edit", "rule_id", "/api/v0/rules"),
        ("alert_template_edit", "template_id", "/api/v0/alert_templates"),
    ],
)
@pytest.mark.parametrize("value", [5, "5"])
async def test_alert_edit_sends_payload_with_id(server, tool, key, path, value):
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool(tool, {"payload": {key: value, "name": "x"}})
    assert [(r.method, r.url.path) for r in requests] == [("PUT", path)]
    assert json.loads(requests[0].content)[key] == value


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "key", "edit_tool"),
    [
        ("alert_rule_add", "rule_id", "alert_rule_edit"),
        ("alert_template_create", "template_id", "alert_template_edit"),
    ],
)
@pytest.mark.parametrize("value", [7, "7", ""])
async def test_alert_add_rejects_id(server, tool, key, edit_tool, value):
    """With a numeric ID LibreNMS edits that object instead of adding one."""
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool(tool, {"payload": {key: value, "name": "x"}})
    assert result.data["status"] == "error"
    assert f"must not include {key}" in result.data["message"]
    assert edit_tool in result.data["message"]
    assert requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "key", "path"),
    [
        ("alert_rule_add", "rule_id", "/api/v0/rules"),
        ("alert_template_create", "template_id", "/api/v0/alert_templates"),
    ],
)
@pytest.mark.parametrize("with_null_id", [False, True])
async def test_alert_add_sends_payload_without_id(
    server, tool, key, path, with_null_id
):
    session, requests, _ = server
    payload = {"name": "x"} | ({key: None} if with_null_id else {})
    async with _borrow(session) as client:
        await client.call_tool(tool, {"payload": payload})
    assert [(r.method, r.url.path) for r in requests] == [("POST", path)]


@pytest.mark.asyncio
async def test_device_wireless_sensors_reads_the_wireless_sensors_route(server):
    """Wireless values live in wireless_sensors, not sensors: a dedicated route."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/wireless-sensors"):
            return httpx2.Response(
                200,
                json={
                    "status": "ok",
                    "wireless_sensors": [
                        {"sensor_class": "frequency", "sensor_current": 5680}
                    ],
                },
            )
        return _librenms_default(request)

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("device_wireless_sensors", {"hostname": "33"})
    assert result.data["wireless_sensors"][0]["sensor_current"] == 5680
    assert [r.url.path for r in requests] == ["/api/v0/devices/33/wireless-sensors"]


@pytest.mark.asyncio
async def test_device_wireless_sensors_passes_the_class(server):
    """sensor_class becomes LibreNMS's "class" query parameter."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool(
            "device_wireless_sensors", {"hostname": "33", "sensor_class": "clients"}
        )
    assert requests[0].url.params["class"] == "clients"


@pytest.mark.asyncio
async def test_device_wireless_sensors_rejects_unknown_devices(server):
    """An unknown device gets "No wireless sensors found"; the lookup names it."""
    session, requests, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/wireless-sensors"):
            return httpx2.Response(
                404, json={"status": "error", "message": "No wireless sensors found"}
            )
        return _unknown_device(request)

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("device_wireless_sensors", {"hostname": "typo"})
    assert result.data["message"] == "Device typo does not exist"
    assert [r.url.path for r in requests] == [
        "/api/v0/devices/typo/wireless-sensors",
        "/api/v0/devices/typo",
    ]


@pytest.mark.asyncio
async def test_device_parents_set_posts_parent_ids(server):
    """POST /devices/{hostname}/parents with the comma-separated parent ids."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool(
            "device_parents_set", {"hostname": "33", "parent_ids": "3,14"}
        )
    posts = [r for r in requests if r.method == "POST"]
    assert [r.url.path for r in posts] == ["/api/v0/devices/33/parents"]
    assert json.loads(posts[0].content) == {"parent_ids": "3,14"}


@pytest.mark.asyncio
async def test_device_parents_clear_deletes_some_or_all(server):
    """DELETE /devices/{hostname}/parents, with parent_ids only when given."""
    session, requests, _ = server
    async with _borrow(session) as client:
        await client.call_tool(
            "device_parents_clear", {"hostname": "33", "parent_ids": "3"}
        )
        await client.call_tool("device_parents_clear", {"hostname": "33"})
    deletes = [r for r in requests if r.method == "DELETE"]
    assert [r.url.path for r in deletes] == ["/api/v0/devices/33/parents"] * 2
    assert json.loads(deletes[0].content) == {"parent_ids": "3"}
    assert deletes[1].content == b""


@pytest.mark.asyncio
async def test_device_parents_clear_refuses_blank_parent_ids(server):
    """A blank parent_ids would make LibreNMS remove every parent."""
    session, requests, _ = server
    async with _borrow(session) as client:
        for blank in ("", "  "):
            result = await client.call_tool(
                "device_parents_clear", {"hostname": "33", "parent_ids": blank}
            )
            assert result.data["status"] == "error"
    assert requests == []


# (tool, args, method, path with query, JSON body): the request each tool sends
# first. Tools that look the device up first, and the graph tools, are covered
# separately below.
TOOL_REQUESTS = [
    ("alerts_get", {}, "GET", "/api/v0/alerts", None),
    (
        "alerts_get",
        {"state": 1, "severity": "critical", "alert_rule": 3, "order": "ASC"},
        "GET",
        "/api/v0/alerts?state=1&severity=critical&alert_rule=3&order=ASC",
        None,
    ),
    (
        "alert_get_by_id",
        {"alert_id": 5},
        "GET",
        "/api/v0/alerts/5?state=" + "%2C".join(str(s) for s in range(16)),
        None,
    ),
    ("alert_acknowledge", {"alert_id": 5}, "PUT", "/api/v0/alerts/5", None),
    (
        "alert_acknowledge",
        {"alert_id": 5, "note": "on it", "until_clear": False},
        "PUT",
        "/api/v0/alerts/5",
        {"note": "on it", "until_clear": False},
    ),
    ("alert_unmute", {"alert_id": 5}, "PUT", "/api/v0/alerts/unmute/5", None),
    ("alert_rules_list", {}, "GET", "/api/v0/rules", None),
    ("alert_rule_get", {"rule_id": 3}, "GET", "/api/v0/rules/3", None),
    (
        "alert_rule_add",
        {"payload": {"name": "r", "severity": "critical"}},
        "POST",
        "/api/v0/rules",
        {"name": "r", "severity": "critical"},
    ),
    (
        "alert_rule_edit",
        {"payload": {"rule_id": 3, "name": "r"}},
        "PUT",
        "/api/v0/rules",
        {"rule_id": 3, "name": "r"},
    ),
    ("alert_rule_delete", {"rule_id": 3}, "DELETE", "/api/v0/rules/3", None),
    ("alert_templates_list", {}, "GET", "/api/v0/alert_templates", None),
    (
        "alert_template_get",
        {"template_id": 2},
        "GET",
        "/api/v0/alert_templates/2",
        None,
    ),
    (
        "alert_template_create",
        {"payload": {"name": "t"}},
        "POST",
        "/api/v0/alert_templates",
        {"name": "t"},
    ),
    (
        "alert_template_edit",
        {"payload": {"template_id": 2, "name": "t"}},
        "PUT",
        "/api/v0/alert_templates",
        {"template_id": 2, "name": "t"},
    ),
    ("bills_list", {}, "GET", "/api/v0/bills", None),
    (
        "bills_list",
        {"period": "previous", "ref": "r1", "custid": "c1"},
        "GET",
        "/api/v0/bills?period=previous&ref=r1&custid=c1",
        None,
    ),
    ("bill_get", {"bill_id": 4}, "GET", "/api/v0/bills/4", None),
    (
        "bill_graph_data",
        {"bill_id": 4, "graph_type": "monthly"},
        "GET",
        "/api/v0/bills/4/graphdata/monthly",
        None,
    ),
    ("bill_history", {"bill_id": 4}, "GET", "/api/v0/bills/4/history", None),
    (
        "bill_history_graph_data",
        {"bill_id": 4, "history_id": 9, "graph_type": "hour"},
        "GET",
        "/api/v0/bills/4/history/9/graphdata/hour",
        None,
    ),
    (
        "bill_create_or_update",
        {"payload": {"bill_name": "b", "ports": [5]}},
        "POST",
        "/api/v0/bills",
        {"bill_name": "b", "ports": [5]},
    ),
    ("bill_delete", {"bill_id": 4}, "DELETE", "/api/v0/bills/4", None),
    ("devices_list", {}, "GET", "/api/v0/devices", None),
    (
        "devices_list",
        {"query": {"type": "os", "query": "linux"}},
        "GET",
        "/api/v0/devices?type=os&query=linux",
        None,
    ),
    (
        "device_add",
        {"payload": {"hostname": "sw1", "community": "public"}},
        "POST",
        "/api/v0/devices",
        {"hostname": "sw1", "community": "public"},
    ),
    ("device_get", {"hostname": "sw1"}, "GET", "/api/v0/devices/sw1", None),
    ("device_delete", {"hostname": "sw1"}, "DELETE", "/api/v0/devices/sw1", None),
    (
        "device_update",
        {"hostname": "sw1", "payload": {"notes": "n"}},
        "PATCH",
        "/api/v0/devices/sw1",
        {"field": "notes", "data": "n"},
    ),
    (
        "device_update",
        {"hostname": "sw1", "payload": {"notes": "n", "ignore": 1}},
        "PATCH",
        "/api/v0/devices/sw1",
        {"field": ["notes", "ignore"], "data": ["n", 1]},
    ),
    ("device_ports", {"hostname": "sw1"}, "GET", "/api/v0/devices/sw1/ports", None),
    (
        "device_ports",
        {"hostname": "sw1", "columns": "port_id,ifName"},
        "GET",
        "/api/v0/devices/sw1/ports?columns=port_id%2CifName",
        None,
    ),
    (
        "device_ports",
        {"hostname": "sw1", "with_vlans": True},
        "GET",
        "/api/v0/devices/sw1/ports?with=vlans",
        None,
    ),
    (
        "device_ports",
        {"hostname": "sw1", "columns": "port_id,ifName", "with_vlans": True},
        "GET",
        "/api/v0/devices/sw1/ports?columns=port_id%2CifName&with=vlans",
        None,
    ),
    (
        "device_port_stack",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/devices/sw1/port_stack",
        None,
    ),
    (
        "device_ports_get",
        {"hostname": "sw1", "ifname": "Gi1"},
        "GET",
        "/api/v0/devices/sw1/ports/Gi1",
        None,
    ),
    (
        "device_availability",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/devices/sw1/availability",
        None,
    ),
    (
        "device_outages",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/devices/sw1/outages",
        None,
    ),
    (
        "device_set_maintenance",
        {"hostname": "sw1", "payload": {"duration": "02:00"}},
        "POST",
        "/api/v0/devices/sw1/maintenance",
        {"duration": "02:00"},
    ),
    ("devicegroups_list", {}, "GET", "/api/v0/devicegroups", None),
    (
        "devicegroup_add",
        {"payload": {"name": "core", "type": "static", "devices": [1]}},
        "POST",
        "/api/v0/devicegroups",
        {"name": "core", "type": "static", "devices": [1]},
    ),
    (
        "devicegroup_update",
        {"name": "core", "payload": {"desc": "d"}},
        "PATCH",
        "/api/v0/devicegroups/core",
        {"desc": "d"},
    ),
    (
        "devicegroup_delete",
        {"name": "core"},
        "DELETE",
        "/api/v0/devicegroups/core",
        None,
    ),
    (
        "devicegroup_devices",
        {"name": "core"},
        "GET",
        "/api/v0/devicegroups/core",
        None,
    ),
    (
        "devicegroup_devices",
        {"name": "core", "full": True},
        "GET",
        "/api/v0/devicegroups/core?full=1",
        None,
    ),
    (
        "devicegroup_set_maintenance",
        {"name": "core", "payload": {"duration": "01:00"}},
        "POST",
        "/api/v0/devicegroups/core/maintenance",
        {"duration": "01:00"},
    ),
    (
        "devicegroup_add_devices",
        {"name": "core", "payload": {"devices": [1, 2]}},
        "POST",
        "/api/v0/devicegroups/core/devices",
        {"devices": [1, 2]},
    ),
    (
        "devicegroup_remove_devices",
        {"name": "core", "payload": {"devices": [2]}},
        "DELETE",
        "/api/v0/devicegroups/core/devices",
        {"devices": [2]},
    ),
    (
        "device_discover",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/devices/sw1/discover",
        None,
    ),
    (
        "device_rename",
        {"hostname": "sw1", "new_hostname": "sw2"},
        "PATCH",
        "/api/v0/devices/sw1/rename/sw2",
        None,
    ),
    (
        "device_maintenance_status",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/devices/sw1/maintenance",
        None,
    ),
    ("device_vlans", {"hostname": "sw1"}, "GET", "/api/v0/devices/sw1/vlans", None),
    (
        "device_eventlog_add",
        {"hostname": "sw1", "payload": {"text": "t", "severity": 2}},
        "POST",
        "/api/v0/devices/sw1/eventlog",
        {"text": "t", "severity": 2},
    ),
    ("device_fdb", {"hostname": "sw1"}, "GET", "/api/v0/devices/sw1/fdb", None),
    ("device_nac", {"hostname": "sw1"}, "GET", "/api/v0/devices/sw1/nac", None),
    (
        "device_wireless_sensors",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/devices/sw1/wireless-sensors",
        None,
    ),
    (
        "device_parents_set",
        {"hostname": "sw1", "parent_ids": "1,2"},
        "POST",
        "/api/v0/devices/sw1/parents",
        {"parent_ids": "1,2"},
    ),
    (
        "device_parents_clear",
        {"hostname": "sw1"},
        "DELETE",
        "/api/v0/devices/sw1/parents",
        None,
    ),
    (
        "device_graphs_list",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/devices/sw1/graphs",
        None,
    ),
    ("health_list", {"hostname": "sw1"}, "GET", "/api/v0/devices/sw1/health", None),
    (
        "health_by_type",
        {"hostname": "sw1", "type": "temperature"},
        "GET",
        "/api/v0/devices/sw1/health/temperature",
        None,
    ),
    (
        "health_sensor_get",
        {"hostname": "sw1", "type": "temperature", "sensor_id": 7},
        "GET",
        "/api/v0/devices/sw1/health/temperature/7",
        None,
    ),
    ("sensors_list", {}, "GET", "/api/v0/resources/sensors", None),
    ("inventory_device", {"hostname": "sw1"}, "GET", "/api/v0/inventory/sw1", None),
    (
        "inventory_device",
        {
            "hostname": "sw1",
            "ent_physical_class": "module",
            "ent_physical_contained_in": 0,
        },
        "GET",
        "/api/v0/inventory/sw1?entPhysicalClass=module&entPhysicalContainedIn=0",
        None,
    ),
    (
        "inventory_device_flat",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/inventory/sw1/all",
        None,
    ),
    ("locations_list", {}, "GET", "/api/v0/resources/locations", None),
    (
        "location_add",
        {"payload": {"location": "DC1", "lat": 1.5, "lng": 2}},
        "POST",
        "/api/v0/locations",
        {"location": "DC1", "lat": 1.5, "lng": 2},
    ),
    (
        "location_delete",
        {"location": "DC1"},
        "DELETE",
        "/api/v0/locations/DC1",
        None,
    ),
    (
        "location_edit",
        {"location": "DC1", "payload": {"lat": 1.5}},
        "PATCH",
        "/api/v0/locations/DC1",
        {"lat": 1.5},
    ),
    ("location_get", {"location": "DC1"}, "GET", "/api/v0/location/DC1", None),
    (
        "location_set_maintenance",
        {"location": "DC1", "payload": {"duration": "02:00"}},
        "POST",
        "/api/v0/locations/DC1/maintenance",
        {"duration": "02:00"},
    ),
    ("logs_eventlog", {}, "GET", "/api/v0/logs/eventlog?start=0&limit=100", None),
    (
        "logs_syslog",
        {
            "start": 10,
            "limit": 5,
            "from_ts": "1700000000",
            "to_ts": "2024-01-02 00:00",
            "sortorder": "ASC",
        },
        "GET",
        "/api/v0/logs/syslog?start=10&limit=5&from=1700000000"
        "&to=2024-01-02+00%3A00&sortorder=ASC",
        None,
    ),
    ("logs_alertlog", {}, "GET", "/api/v0/logs/alertlog?start=0&limit=100", None),
    ("logs_authlog", {}, "GET", "/api/v0/logs/authlog?start=0&limit=100", None),
    (
        "logs_syslogsink",
        {"payload": [{"msg": "m", "host": "sw1"}]},
        "POST",
        "/api/v0/syslogsink",
        [{"msg": "m", "host": "sw1"}],
    ),
    (
        "arp_search",
        {"query": "10.0.0.1"},
        "GET",
        "/api/v0/resources/ip/arp/10.0.0.1",
        None,
    ),
    (
        "bgp_sessions",
        {
            "asn": 65000,
            "remote_asn": "65001",
            "remote_address": "192.0.2.1",
            "local_address": "192.0.2.2",
            "bgp_descr": "%peer%",
            "bgp_state": "established",
            "bgp_adminstate": "start",
            "bgp_family": 4,
        },
        "GET",
        "/api/v0/bgp?asn=65000&remote_asn=65001&remote_address=192.0.2.1"
        "&local_address=192.0.2.2&bgp_descr=%25peer%25&bgp_state=established"
        "&bgp_adminstate=start&bgp_family=4",
        None,
    ),
    ("bgp_session_get", {"bgp_id": 3}, "GET", "/api/v0/bgp/3", None),
    (
        "bgp_session_edit",
        {"bgp_id": 3, "payload": {"bgp_descr": "d"}},
        "POST",
        "/api/v0/bgp/3",
        {"bgp_descr": "d"},
    ),
    ("routing_ip_addresses", {}, "GET", "/api/v0/resources/ip/addresses", None),
    ("switching_vlans", {}, "GET", "/api/v0/resources/vlans", None),
    ("switching_links", {}, "GET", "/api/v0/resources/links", None),
    (
        "fdb_lookup",
        {"mac": "aabbccddeeff"},
        "GET",
        "/api/v0/resources/fdb/aabbccddeeff",
        None,
    ),
    ("ospf_list", {}, "GET", "/api/v0/ospf", None),
    ("ospf_ports", {}, "GET", "/api/v0/ospf_ports", None),
    ("vrf_list", {}, "GET", "/api/v0/routing/vrf", None),
    ("nac_list", {}, "GET", "/api/v0/resources/nac", None),
    (
        "nac_list",
        {"mac": "aabbccddeeff"},
        "GET",
        "/api/v0/resources/nac/aabbccddeeff",
        None,
    ),
    ("oxidized_list", {}, "GET", "/api/v0/oxidized", None),
    (
        "oxidized_config_get",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/oxidized/config/sw1",
        None,
    ),
    (
        "oxidized_config_search",
        {"search": "ip route"},
        "GET",
        "/api/v0/oxidized/config/search/ip%20route",
        None,
    ),
    ("poller_group_get", {}, "GET", "/api/v0/poller_group", None),
    ("port_security_list", {}, "GET", "/api/v0/port_security", None),
    (
        "port_security_device",
        {"hostname": "sw1"},
        "GET",
        "/api/v0/port_security/device/sw1",
        None,
    ),
    (
        "port_security_port",
        {"port_id": 5},
        "GET",
        "/api/v0/port_security/port/5",
        None,
    ),
    ("ports_list", {}, "GET", "/api/v0/ports", None),
    (
        "ports_list",
        {"query": {"columns": "port_id,ifAlias"}},
        "GET",
        "/api/v0/ports?columns=port_id%2CifAlias",
        None,
    ),
    ("ports_search", {"search": "uplink"}, "GET", "/api/v0/ports/search/uplink", None),
    (
        "ports_search_field",
        {"field": "ifAlias", "search": "uplink"},
        "GET",
        "/api/v0/ports/search/ifAlias/uplink",
        None,
    ),
    (
        "ports_search_mac",
        {"mac": "aa:bb:cc:dd:ee:ff"},
        "GET",
        "/api/v0/ports/mac/aa%3Abb%3Acc%3Add%3Aee%3Aff",
        None,
    ),
    ("port_get", {"port_id": 5}, "GET", "/api/v0/ports/5", None),
    (
        "port_get",
        {"port_id": 5, "with_vlans": True},
        "GET",
        "/api/v0/ports/5?with=vlans",
        None,
    ),
    (
        "port_get",
        {"port_id": 5, "with_statistics": True},
        "GET",
        "/api/v0/ports/5?with=statistics",
        None,
    ),
    ("port_counters", {"port_id": 5}, "GET", "/api/v0/ports/5?with=statistics", None),
    ("port_ip_info", {"port_id": 5}, "GET", "/api/v0/ports/5/ip", None),
    ("port_transceiver", {"port_id": 5}, "GET", "/api/v0/ports/5/transceiver", None),
    (
        "port_description_get",
        {"port_id": 5},
        "GET",
        "/api/v0/ports/5/description",
        None,
    ),
    (
        "port_description_update",
        {"port_id": 5, "payload": {"description": "uplink"}},
        "PATCH",
        "/api/v0/ports/5/description",
        {"description": "uplink"},
    ),
    ("port_groups_list", {}, "GET", "/api/v0/port_groups", None),
    (
        "port_group_add",
        {"payload": {"name": "g", "desc": "d"}},
        "POST",
        "/api/v0/port_groups",
        {"name": "g", "desc": "d"},
    ),
    ("port_group_list_ports", {"name": "g"}, "GET", "/api/v0/port_groups/g", None),
    (
        "port_group_assign",
        {"port_group_id": 2, "payload": {"port_ids": [5]}},
        "POST",
        "/api/v0/port_groups/2/assign",
        {"port_ids": [5]},
    ),
    (
        "port_group_remove",
        {"port_group_id": 2, "payload": {"port_ids": [5]}},
        "POST",
        "/api/v0/port_groups/2/remove",
        {"port_ids": [5]},
    ),
    ("port_fdb", {"port_id": 5}, "GET", "/api/v0/ports/5/fdb", None),
    ("services_list", {}, "GET", "/api/v0/services", None),
    (
        "services_list",
        {"state": 2, "service_type": "http"},
        "GET",
        "/api/v0/services?state=2&type=http",
        None,
    ),
    (
        "services_for_device",
        {"hostname": "sw1", "state": 0, "service_type": "ssh"},
        "GET",
        "/api/v0/services/sw1?state=0&type=ssh",
        None,
    ),
    (
        "service_edit",
        {"service_id": 3, "payload": {"service_desc": "d"}},
        "PATCH",
        "/api/v0/services/3",
        {"service_desc": "d"},
    ),
    ("service_delete", {"service_id": 3}, "DELETE", "/api/v0/services/3", None),
    ("system_info", {}, "GET", "/api/v0/system", None),
    ("ping", {}, "GET", "/api/v0/ping", None),
]

# Arguments that reach LibreNMS for the tools left out of TOOL_REQUESTS.
OTHER_TOOL_ARGS = {
    "device_links": {"hostname": "sw1"},
    "service_add": {"hostname": "sw1", "payload": {"type": "http"}},
    "device_graph": {"hostname": "sw1", "graph_type": "device_bits"},
    "port_graph": {"hostname": "sw1", "ifname": "Gi1"},
    "port_group_graph": {"port_ids": [5, 6]},
    "bill_graph": {"bill_id": 4, "graph_type": "bits"},
    "bill_history_graph": {"bill_id": 4, "history_id": 9, "graph_type": "day"},
}
IMAGE_TOOLS = {
    "device_graph",
    "port_graph",
    "port_group_graph",
    "bill_graph",
    "bill_history_graph",
}
# One set of arguments per tool: its first (simplest) TOOL_REQUESTS entry.
TOOL_ARGS = {
    **{tool: args for tool, args, *_ in reversed(TOOL_REQUESTS)},
    **OTHER_TOOL_ARGS,
}


def _sent(request: httpx2.Request) -> tuple[str, str, object]:
    body = json.loads(request.content) if request.content else None
    return request.method, request.url.raw_path.decode(), body


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "args", "method", "path", "body"), TOOL_REQUESTS)
async def test_tools_send_the_documented_request(
    server, tool, args, method, path, body
):
    session, requests, _ = server
    async with _borrow(session) as client:
        result = await client.call_tool(tool, args)
    assert _sent(requests[0]) == (method, path, body)
    assert isinstance(result.data, dict)


@pytest.mark.asyncio
async def test_every_tool_is_exercised(tools_server):
    """New tools must be added to the tables above, so they are tested too."""
    assert {tool.name for tool in await tools_server.list_tools()} == set(TOOL_ARGS)


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", sorted(TOOL_ARGS))
async def test_timeouts_are_reported_by_every_tool(server, tool):
    """A ReadTimeout has an empty message; tools used to report just ''."""
    session, requests, set_handler = server

    def time_out(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("", request=request)

    set_handler(time_out)
    async with _borrow(session) as client:
        if tool in IMAGE_TOOLS:
            with pytest.raises(ToolError) as exc:
                await client.call_tool(tool, TOOL_ARGS[tool])
            message = str(exc.value)
        else:
            result = await client.call_tool(tool, TOOL_ARGS[tool])
            assert result.data["status"] == "error"
            message = result.data["message"]
    method, path, _ = _sent(requests[0])
    endpoint = path.removeprefix("/api/v0/").split("?")[0]
    assert message.endswith(
        f"Could not get an answer from LibreNMS for {method} {endpoint}: ReadTimeout"
    )
    assert len(requests) == 1


def _list_answer(key: str | None, entries: list):
    """Answer device lookups with a device, every other request with entries."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        parts = request.url.path.split("/")
        if len(parts) == 5 and parts[3] == "devices":
            return _librenms_default(request)
        body = entries if key is None else {"status": "ok", key: entries}
        return httpx2.Response(200, json=body)

    return handler


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "key"),
    [
        ("alerts_get", "alerts"),
        ("alert_rules_list", "rules"),
        ("alert_templates_list", "alert_templates"),
        ("bills_list", "bills"),
        ("bill_history", "bill_history"),
        ("devices_list", "devices"),
        ("device_ports", "ports"),
        ("device_port_stack", "mappings"),
        ("device_outages", "outages"),
        ("devicegroups_list", "groups"),
        ("devicegroup_devices", "devices"),
        ("device_vlans", "vlans"),
        ("device_links", "links"),
        ("device_fdb", "ports_fdb"),
        ("device_nac", "ports_nac"),
        ("health_list", "graphs"),
        ("health_by_type", "graphs"),
        ("sensors_list", "sensors"),
        ("inventory_device", "inventory"),
        ("inventory_device_flat", "inventory"),
        ("locations_list", "locations"),
        ("bgp_sessions", "bgp_sessions"),
        ("routing_ip_addresses", "ip_addresses"),
        ("switching_vlans", "vlans"),
        ("switching_links", "links"),
        ("ospf_list", "ospf"),
        ("ospf_ports", "ospf_ports"),
        ("vrf_list", "vrfs"),
        ("nac_list", "nac"),
        ("port_security_list", "port"),
        ("port_security_device", "port"),
        ("ports_list", "ports"),
        ("ports_search", "ports"),
        ("ports_search_field", "ports"),
        ("ports_search_mac", "ports"),
        ("port_groups_list", "groups"),
        ("port_group_list_ports", "ports"),
        ("port_fdb", "macs"),
    ],
)
async def test_list_tools_page_through_the_librenms_list(server, tool, key):
    session, _, set_handler = server
    set_handler(_list_answer(key, [{"n": 1}, {"n": 2}, {"n": 3}]))
    args = {**TOOL_ARGS[tool], "limit": 1, "offset": 1}
    async with _borrow(session) as client:
        result = await client.call_tool(tool, args)
    assert result.data[key] == [{"n": 2}]
    assert (result.data["count"], result.data["total"]) == (1, 3)
    assert (result.data["limit"], result.data["offset"]) == (1, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args", "answer", "key"),
    [
        # Oxidized answers with bare lists, which are wrapped to be paged.
        ("oxidized_list", {}, [{"n": 1}, {"n": 2}], "devices"),
        ("oxidized_config_search", {"search": "acl"}, [{"n": 1}, {"n": 2}], "nodes"),
        # Services come grouped per device; they are paged one by one.
        (
            "services_list",
            {},
            {"status": "ok", "services": [[{"n": 1}], [{"n": 2}]]},
            "services",
        ),
        (
            "services_for_device",
            {"hostname": "sw1"},
            {"status": "ok", "services": [[{"n": 1}, {"n": 2}]]},
            "services",
        ),
    ],
)
async def test_list_answers_are_reshaped_before_paging(server, tool, args, answer, key):
    session, _, set_handler = server
    set_handler(lambda _r: httpx2.Response(200, json=answer))
    async with _borrow(session) as client:
        result = await client.call_tool(tool, {**args, "limit": 1, "offset": 1})
    assert result.data[key] == [{"n": 2}]
    assert result.data["total"] == 2


@pytest.mark.asyncio
async def test_oxidized_config_get_wraps_a_list_answer(server):
    session, _, set_handler = server
    set_handler(lambda _r: httpx2.Response(200, json=["hostname sw1", "!"]))
    async with _borrow(session) as client:
        result = await client.call_tool("oxidized_config_get", {"hostname": "sw1"})
    assert result.data == {"configs": ["hostname sw1", "!"]}


@pytest.mark.asyncio
async def test_acknowledging_an_existing_alert_passes_the_answer_on(server):
    session, _, set_handler = server
    answer = {"status": "ok", "message": "Alert has been acknowledged"}
    set_handler(lambda _r: httpx2.Response(200, json=answer))
    async with _borrow(session) as client:
        result = await client.call_tool("alert_acknowledge", {"alert_id": 5})
    assert result.data == answer


def _image_answer(_request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(
        200, content=b"\x89PNG", headers={"content-type": "image/png"}
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "args", "path"),
    [
        (
            "device_graph",
            {
                "hostname": "sw1",
                "graph_type": "device_bits",
                "from_time": "-1w",
                "to_time": "-1d",
                "width": 800,
                "height": 200,
                "legend": False,
            },
            "/api/v0/devices/sw1/device_bits"
            "?graph_type=png&from=-1w&to=-1d&width=800&height=200&legend=no",
        ),
        (
            "port_graph",
            {"hostname": "sw1", "ifname": "Gi0/1", "graph_type": "errors"},
            "/api/v0/devices/sw1/ports/Gi0%2F1/port_errors?graph_type=png",
        ),
        (
            "port_group_graph",
            {"port_ids": [5, 6], "legend": True},
            "/api/v0/portgroups/multiport/bits/5%2C6?graph_type=png&legend=yes",
        ),
    ],
)
async def test_graph_tools_return_the_rendered_image(server, tool, args, path):
    session, requests, set_handler = server
    set_handler(_image_answer)
    async with _borrow(session) as client:
        result = await client.call_tool(tool, args)
    assert [r.url.raw_path.decode() for r in requests] == [path]
    [image] = result.content
    assert (image.type, image.mime_type) == ("image", "image/png")


@pytest.mark.asyncio
async def test_port_graph_does_not_fall_back_for_other_graph_types(server):
    """Only 'bits' has a port-ID route; other types report the failure."""
    session, requests, set_handler = server
    set_handler(lambda _r: httpx2.Response(404, text="<html>Not Found</html>"))
    async with _borrow(session) as client:
        with pytest.raises(ToolError, match="Could not render the errors graph"):
            await client.call_tool(
                "port_graph",
                {"hostname": "sw1", "ifname": "Te2/7", "graph_type": "errors"},
            )
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_ambiguous_group_name_with_a_slash_is_refused(server):
    session, requests, set_handler = server
    set_handler(_device_groups((1, "core/a"), (2, "core/a")))
    async with _borrow(session) as client:
        result = await client.call_tool("devicegroup_delete", {"name": "core/a"})
    assert result.data == {
        "status": "error",
        "message": "Device group name 'core/a' is ambiguous (IDs 1, 2); use the ID",
    }
    assert [r.method for r in requests] == ["GET"]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", sorted(IMAGE_TOOLS))
async def test_graph_tools_report_a_json_answer_as_is(server, tool):
    """The 'not an image' explanation is not wrapped in a second message."""
    session, _, _ = server
    async with _borrow(session) as client:
        with pytest.raises(ToolError) as exc:
            await client.call_tool(tool, TOOL_ARGS[tool])
    assert str(exc.value).startswith(
        "Expected an image from the LibreNMS graph endpoint, got 'application/json'"
    )


@pytest.mark.asyncio
async def test_device_ports_get_reports_a_non_json_error(server):
    """A 502 is not retried by port ID; its status and page are reported."""
    session, requests, set_handler = server
    set_handler(lambda _r: httpx2.Response(502, text="<html>Bad Gateway</html>"))
    async with _borrow(session) as client:
        result = await client.call_tool(
            "device_ports_get", {"hostname": "sw1", "ifname": "Gi1"}
        )
    assert result.data == {
        "status": "error",
        "message": "LibreNMS returned HTTP 502 for GET devices/sw1/ports/Gi1: "
        "non-JSON response: <html>Bad Gateway</html>",
    }
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_services_list_pages_an_unexpected_bare_list(server):
    session, _, set_handler = server
    set_handler(lambda _r: httpx2.Response(200, json=[{"n": 1}, {"n": 2}]))
    async with _borrow(session) as client:
        result = await client.call_tool("services_list", {"limit": 1})
    assert result.data == {
        "items": [{"n": 1}],
        "count": 1,
        "total": 2,
        "limit": 1,
        "offset": 0,
    }


def _port_with(request: httpx2.Request) -> httpx2.Response:
    """Answer ports/{id} like LibreNMS, adding the one relation asked for."""
    port = {
        "port_id": 7,
        "device_id": 3,
        "ifName": "Gi0/1",
        "ifAlias": "uplink",
        "ifOperStatus": "up",
        "ifAdminStatus": "up",
        "ifSpeed": 1000000000,
        "ifInErrors": 10,
        "ifInErrors_delta": 2,
        "ifInErrors_rate": 0,
        "ifOutErrors": 0,
        "ifOutErrors_delta": 0,
        "ifOutErrors_rate": 0,
        "ifInUcastPkts_rate": 1500,
        "ifOutUcastPkts_rate": 900,
        "ifInOctets_rate": 125000,
        "ifOutOctets_rate": 50000,
        "poll_time": 1796900641,
        "poll_period": 300,
    }
    relation = request.url.params.get("with")
    if relation == "vlans":
        port["vlans"] = [{"vlan": 10}]
    elif relation == "statistics":
        port["statistics"] = [
            {
                "port_id": 7,
                "ifInDiscards": 5000,
                "ifInDiscards_delta": 600,
                "ifInDiscards_rate": 2,
                "ifOutDiscards": 42,
                "ifOutDiscards_delta": 3,
                "ifOutDiscards_rate": 0,
                "ifInNUcastPkts_rate": 12,
                "ifOutNUcastPkts_rate": 4,
            }
        ]
    return httpx2.Response(200, json={"status": "ok", "port": [port]})


@pytest.mark.asyncio
async def test_port_get_merges_vlans_and_statistics(server):
    """LibreNMS loads one relation per request, so both need two requests."""
    session, requests, set_handler = server
    set_handler(_port_with)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "port_get", {"port_id": 7, "with_vlans": True, "with_statistics": True}
        )
    assert [str(r.url.params.get("with")) for r in requests] == ["vlans", "statistics"]
    port = result.data["port"][0]
    assert port["vlans"] == [{"vlan": 10}]
    assert port["statistics"][0]["ifInDiscards_delta"] == 600


@pytest.mark.asyncio
async def test_port_get_reports_a_failed_second_relation(server):
    session, _, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.params.get("with") == "statistics":
            return httpx2.Response(200, json={"status": "ok", "port": []})
        return _port_with(request)

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool(
            "port_get", {"port_id": 7, "with_vlans": True, "with_statistics": True}
        )
    assert result.data == {"status": "error", "message": "Port 7 does not exist"}


@pytest.mark.asyncio
async def test_port_counters_summarizes_errors_and_discards(server):
    session, _, set_handler = server
    set_handler(_port_with)
    async with _borrow(session) as client:
        result = await client.call_tool("port_counters", {"port_id": 7})
    assert result.data == {
        "status": "ok",
        "port": {
            "port_id": 7,
            "device_id": 3,
            "ifName": "Gi0/1",
            "ifAlias": "uplink",
            "ifOperStatus": "up",
            "ifAdminStatus": "up",
            "ifSpeed": 1000000000,
        },
        "poll_time": 1796900641,
        "poll_period": 300,
        "in": {
            "errors": {"total": 10, "delta": 2, "rate": 0},
            "discards": {"total": 5000, "delta": 600, "rate": 2},
            "unicast_pps": 1500,
            "non_unicast_pps": 12,
            "broadcast_pps": None,
            "multicast_pps": None,
            "bps": 1000000,
        },
        "out": {
            "errors": {"total": 0, "delta": 0, "rate": 0},
            "discards": {"total": 42, "delta": 3, "rate": 0},
            "unicast_pps": 900,
            "non_unicast_pps": 4,
            "broadcast_pps": None,
            "multicast_pps": None,
            "bps": 400000,
        },
        "discards_available": True,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("statistics", [[], None])
async def test_port_counters_without_statistics_marks_discards_missing(
    server, statistics
):
    """No statistics row, or a LibreNMS older than 26.6.0 that ignores 'with'."""
    session, _, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = _port_with(request).json()
        if statistics is None:
            del body["port"][0]["statistics"]
        else:
            body["port"][0]["statistics"] = statistics
        return httpx2.Response(200, json=body)

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("port_counters", {"port_id": 7})
    assert result.data["discards_available"] is False
    assert result.data["in"]["discards"] is None
    assert result.data["out"]["non_unicast_pps"] is None
    assert result.data["in"]["errors"] == {"total": 10, "delta": 2, "rate": 0}
    assert "older than 26.6.0" in result.data["note"]


@pytest.mark.asyncio
async def test_port_counters_takes_non_unicast_from_broadcast_and_multicast(server):
    """Devices with ifXTable often report the deprecated NUcast counter as 0."""
    session, _, set_handler = server

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = _port_with(request).json()
        body["port"][0]["statistics"][0].update(
            {
                "ifInNUcastPkts_rate": 0,
                "ifOutNUcastPkts_rate": 0,
                "ifInBroadcastPkts_rate": 14,
                "ifInMulticastPkts_rate": 3,
                "ifOutBroadcastPkts_rate": 2,
                "ifOutMulticastPkts_rate": None,
            }
        )
        return httpx2.Response(200, json=body)

    set_handler(handler)
    async with _borrow(session) as client:
        result = await client.call_tool("port_counters", {"port_id": 7})
    assert result.data["in"]["non_unicast_pps"] == 17
    assert result.data["in"]["broadcast_pps"] == 14
    assert result.data["in"]["multicast_pps"] == 3
    assert result.data["out"]["non_unicast_pps"] == 2
    assert result.data["out"]["multicast_pps"] is None
