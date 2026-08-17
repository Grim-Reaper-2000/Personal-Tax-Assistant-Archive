import asyncio

import tools.highq as highq


class FakeResponse:
    def __init__(self, status_code=200, *, text="", json_data=None):
        self.status_code = status_code
        self.text = text
        self._json_data = json_data

    @property
    def is_success(self):
        return 200 <= self.status_code < 300

    def json(self):
        if self._json_data is None:
            raise ValueError("not json")
        return self._json_data


class RecordingClient:
    def __init__(self, responses, calls):
        self.responses = list(responses)
        self.calls = calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return self.responses.pop(0)

    async def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self.responses.pop(0)

    async def put(self, url, **kwargs):
        self.calls.append(("PUT", url, kwargs))
        return self.responses.pop(0)


def install_client(monkeypatch, responses):
    calls = []
    monkeypatch.setattr(highq, "_cfg", lambda: {"base": "https://example.highq.test", "key": "token"})
    monkeypatch.setattr(highq, "_auth_header", lambda: {"Authorization": "Bearer token"})
    monkeypatch.setattr(
        highq.httpx,
        "AsyncClient",
        lambda *args, **kwargs: RecordingClient(responses, calls),
    )
    return calls


def test_workspace_preflight_uses_canonical_read_endpoints(monkeypatch):
    calls = install_client(
        monkeypatch,
        [FakeResponse(json_data={"result": index}) for index in range(16)],
    )

    async def exercise():
        return [
            await highq.highq_list_sites(),
            await highq.highq_get_site(7),
            await highq.highq_list_site_templates(),
            await highq.highq_list_site_categories(),
            await highq.highq_list_site_users(7),
            await highq.highq_list_site_groups(7),
            await highq.highq_get_site_user_roles(7, "person+tax@example.com"),
            await highq.highq_get_group_module_permissions(7, 11),
            await highq.highq_get_user_module_permissions(7, 12),
            await highq.highq_list_isheets(7),
            await highq.highq_list_isheet_columns(21),
            await highq.highq_get_isheet_permissions(21),
            await highq.highq_list_site_folders(7),
            await highq.highq_list_folder_items(31),
            await highq.highq_get_folder_permissions(31),
            await highq.highq_get_document_info(41),
        ]

    results = asyncio.run(exercise())

    assert all(result["success"] is True for result in results)
    assert [(method, url) for method, url, _ in calls] == [
        ("GET", "https://example.highq.test/api/1/sites"),
        ("GET", "https://example.highq.test/api/1/sites/7"),
        ("GET", "https://example.highq.test/api/1/sitetemplates"),
        ("GET", "https://example.highq.test/api/1/sitecategories"),
        ("GET", "https://example.highq.test/api/3/sites/7/users"),
        ("GET", "https://example.highq.test/api/3/sites/7/groups"),
        ("GET", "https://example.highq.test/api/17/sites/7/users/person+tax@example.com/roles"),
        ("GET", "https://example.highq.test/api/3/sites/7/groups/11/modulepermissions"),
        ("GET", "https://example.highq.test/api/3/sites/7/users/12/modulepermissions"),
        ("GET", "https://example.highq.test/api/3/isheets/admin"),
        ("GET", "https://example.highq.test/api/3/isheets/admin/21/columns"),
        ("GET", "https://example.highq.test/api/3/isheets/admin/21/permissions"),
        ("GET", "https://example.highq.test/api/3/sites/7/folders"),
        ("GET", "https://example.highq.test/api/1/folders/31/items"),
        ("GET", "https://example.highq.test/api/3/folders/31/permissions"),
        ("GET", "https://example.highq.test/api/1/files/41"),
    ]
    assert calls[0][2]["params"] == {"filterby": "all", "offset": 0, "limit": 100}
    assert calls[4][2]["params"] == {"offset": 0, "limit": 100}
    assert calls[9][2]["params"] == {"siteid": 7, "onlyDeletedIsheet": False}
    assert calls[13][2]["params"] == {"offset": 0, "limit": 100, "ordertype": "name"}


def test_workspace_preflight_preserves_xml_structure(monkeypatch):
    calls = install_client(
        monkeypatch,
        [
            FakeResponse(
                text=(
                    "<sites><site id='7'><sitename>Example</sitename></site>"
                    "<site id='8'><sitename>Second</sitename></site></sites>"
                )
            )
        ],
    )

    result = asyncio.run(highq.highq_list_sites())

    assert calls[0][2]["headers"]["Accept"] == "application/json, application/xml"
    assert result["data"] == {
        "sites": {
            "site": [
                {"@id": "7", "sitename": "Example"},
                {"@id": "8", "sitename": "Second"},
            ]
        }
    }


def test_isheet_items_use_canonical_offset_limit_pagination(monkeypatch):
    calls = install_client(
        monkeypatch,
        [
            FakeResponse(
                text=(
                    "<items><item itemid='1'><column attributecolumnid='5703'>"
                    "<rawdata><value>First</value></rawdata></column></item>"
                    "<nextstartpos>100</nextstartpos></items>"
                )
            ),
            FakeResponse(
                text=(
                    "<items><item itemid='2'><column attributecolumnid='5703'>"
                    "<rawdata><value>Second</value></rawdata></column></item></items>"
                )
            ),
        ],
    )

    records = asyncio.run(highq._fetch_isheet_all_pages(321))

    assert [record["item_id"] for record in records] == ["1", "2"]
    assert [call[2]["params"] for call in calls] == [
        {"offset": 0, "limit": 100},
        {"offset": 100, "limit": 100},
    ]
    assert all(
        {"siteid", "page", "pagesize"}.isdisjoint(call[2]["params"])
        for call in calls
    )


def test_isheet_items_accept_legacy_pagination_response_metadata(monkeypatch):
    calls = install_client(
        monkeypatch,
        [
            FakeResponse(
                text=(
                    "<isheet><data><item itemid='1'/></data><paginationinfo>"
                    "<totalitems>2</totalitems><pagesize>1</pagesize>"
                    "</paginationinfo></isheet>"
                )
            ),
            FakeResponse(
                text=(
                    "<isheet><data><item itemid='2'/></data><paginationinfo>"
                    "<totalitems>2</totalitems><pagesize>1</pagesize>"
                    "</paginationinfo></isheet>"
                )
            ),
        ],
    )

    records = asyncio.run(highq._fetch_isheet_all_pages(321, limit=1))

    assert [record["item_id"] for record in records] == ["1", "2"]
    assert [call[2]["params"] for call in calls] == [
        {"offset": 0, "limit": 1},
        {"offset": 1, "limit": 1},
    ]


def test_add_isheet_row_polls_progressive_key_to_final_item(monkeypatch):
    calls = install_client(
        monkeypatch,
        [
            FakeResponse(
                text=(
                    "<progressivekeyresponse><progressivekey>abc-123</progressivekey>"
                    "<progressivekeystatus>INPROGRESS</progressivekeystatus>"
                    "</progressivekeyresponse>"
                )
            ),
            FakeResponse(
                text=(
                    "<progressivekeyresponse><progressivekeystatus>DONE</progressivekeystatus>"
                    "<items><item><itemid>64095</itemid><status>SUCCESS</status>"
                    "<statuscode>200</statuscode><message>Record added successfully</message>"
                    "</item></items></progressivekeyresponse>"
                )
            ),
        ],
    )

    result = asyncio.run(highq.hq_add_isheet_row(321, {5703: "A & B <Holdings>"}))

    assert result == {
        "success": True,
        "isheet_id": 321,
        "progressive_key": "abc-123",
        "progressive_status": "DONE",
        "new_item_id": "64095",
        "new_item_ids": ["64095"],
        "item_results": [
            {
                "itemid": "64095",
                "status": "SUCCESS",
                "statuscode": "200",
                "message": "Record added successfully",
            }
        ],
        "http_status": 200,
    }
    assert [(method, url) for method, url, _ in calls] == [
        ("POST", "https://example.highq.test/api/3/isheet/321/items"),
        ("POST", "https://example.highq.test/api/3/progressivekeystatus/abc-123"),
    ]
    assert "siteid" not in calls[0][2]
    assert b"A &amp; B &lt;Holdings&gt;" in calls[0][2]["content"]


def test_add_isheet_row_reports_progressive_failure(monkeypatch):
    install_client(
        monkeypatch,
        [
            FakeResponse(
                text=(
                    "<progressivekeyresponse><progressivekey>failed-key</progressivekey>"
                    "<progressivekeystatus>FAIL</progressivekeystatus>"
                    "<message>Validation failed</message></progressivekeyresponse>"
                )
            )
        ],
    )

    result = asyncio.run(highq.hq_add_isheet_row(321, {5703: "Example"}))

    assert result["success"] is False
    assert result["progressive_status"] == "FAIL"
    assert result["error"] == "Validation failed"


def test_update_isheet_item_uses_only_canonical_path_and_body(monkeypatch):
    calls = install_client(monkeypatch, [FakeResponse(status_code=200)])

    result = asyncio.run(highq.highq_update_isheet_item(321, "64095", {5703: "A & B"}))

    assert result["success"] is True
    assert calls[0][0:2] == (
        "PUT",
        "https://example.highq.test/api/3/isheet/321/items/64095",
    )
    assert "params" not in calls[0][2]
    assert calls[0][2]["headers"]["Accept"] == "application/xml"
    assert b"A &amp; B" in calls[0][2]["content"]


def test_highq_contract_tools_have_explicit_canonical_authorization():
    names = {
        "highq_list_sites",
        "highq_get_site",
        "highq_list_site_templates",
        "highq_list_site_categories",
        "highq_list_site_users",
        "highq_list_site_groups",
        "highq_get_site_user_roles",
        "highq_get_group_module_permissions",
        "highq_get_user_module_permissions",
        "highq_list_isheets",
        "highq_list_isheet_columns",
        "highq_get_isheet_permissions",
        "highq_list_site_folders",
        "highq_list_folder_items",
        "highq_get_folder_permissions",
        "highq_get_document_info",
        "hq_add_isheet_row",
    }
    by_name = {tool["name"]: tool for tool in highq.TOOLS}

    assert names <= by_name.keys()
    assert all(
        by_name[name]["authorization"]["classification_source"].startswith(
            "canonical_highq_openapi:"
        )
        for name in names
    )
    assert by_name["hq_add_isheet_row"]["authorization"]["risk"] == "write"
    assert all(
        by_name[name]["authorization"]["risk"] == "read_only"
        for name in names - {"hq_add_isheet_row"}
    )


def test_duplicate_isheet_alias_is_removed_from_runtime_catalogue():
    by_name = {tool["name"]: tool for tool in highq.TOOLS}

    assert not hasattr(highq, "hq_get_isheets")
    assert "hq_get_isheets" not in by_name
    assert "hq_get_isheets" not in highq.HANDLERS
    assert by_name["highq_get_isheet_items"]["authorization"] == {
        "risk": "read_only",
        "classification_source": "canonical_highq_openapi:getISheetItems",
    }
