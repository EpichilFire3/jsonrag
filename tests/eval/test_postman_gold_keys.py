"""The gold key of each request of a Postman collection, and the pointer of the request it names (generalization spec,
Behaviour 29; ticket criterion 1).

A gold key is the request's id when it has one, else its folder names and its own name joined by `/`, each with `~` and
`/` escaped as in a JSON Pointer (`~` to `~0` first, `/` to `~1` second). A folder is an item holding `item`; a request
is an item holding `request`. The items are the collection's `/item` list, so the first request at the top is `/item/0`.
"""

import pytest

from jsonrag_eval.postman_transfer import index_requests

GET_HEALTH = {"method": "GET", "url": "https://api.example/health"}
LIST_USERS = {"method": "GET", "url": "https://api.example/users"}


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        pytest.param(
            [{"id": "8f1c-ping", "name": "Ping", "request": GET_HEALTH}],
            {"8f1c-ping": "/item/0"},
            id="request-with-an-id",
        ),
        pytest.param(
            [{"name": "Users", "item": [{"id": "c0ffee-01", "name": "List users", "request": LIST_USERS}]}],
            {"c0ffee-01": "/item/0/item/0"},
            id="request-with-an-id-inside-a-folder",
        ),
        pytest.param(
            [
                {"name": "Health", "request": GET_HEALTH},
                {"name": "Users", "item": [{"name": "List users", "request": LIST_USERS}]},
            ],
            {"Health": "/item/0", "Users/List users": "/item/1/item/0"},
            id="request-without-an-id-at-the-top-and-in-a-folder",
        ),
        pytest.param(
            [{"name": "Admin", "item": [{"name": "Users", "item": [{"name": "List users", "request": LIST_USERS}]}]}],
            {"Admin/Users/List users": "/item/0/item/0/item/0"},
            id="request-two-folders-deep",
        ),
        pytest.param(
            [{"name": "v1/admin", "item": [{"name": "Get ~user", "request": LIST_USERS}]}],
            {"v1~1admin/Get ~0user": "/item/0/item/0"},
            # Escaping `/` before `~` would give v1~01admin.
            id="slash-and-tilde-escaped-as-in-a-pointer",
        ),
        pytest.param(
            [{"name": "a~1b", "request": GET_HEALTH}],
            {"a~01b": "/item/0"},
            id="name-holding-a-literal-tilde-one",
        ),
        pytest.param([], {}, id="no-items"),
    ],
)
def test_requests_are_keyed_by_id_else_by_escaped_folder_path(items, expected):
    assert index_requests(items) == expected
