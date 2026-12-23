import app


def _dock_app(guid, bundle):
    return {
        "GUID": guid,
        "tile-data": {"bundle-identifier": bundle, "file-label": bundle},
    }


def test_cleanup_removes_only_chrome_entries_added_during_run():
    baseline = {
        "persistent-apps": {"chrome-pinned"},
        "persistent-others": set(),
        "recent-apps": {"chrome-old"},
    }
    prefs = {
        "persistent-apps": [
            _dock_app("chrome-pinned", "com.google.Chrome"),
            _dock_app("other-pin", "com.example.Other"),
        ],
        "persistent-others": [],
        "recent-apps": [
            _dock_app("chrome-old", "com.google.Chrome"),
            _dock_app("chrome-added", "com.google.Chrome"),
        ],
    }

    changed = app._remove_new_chrome_dock_entries(prefs, baseline)

    assert changed is True
    assert [item["GUID"] for item in prefs["persistent-apps"]] == ["chrome-pinned", "other-pin"]
    assert [item["GUID"] for item in prefs["recent-apps"]] == ["chrome-old"]


def test_cleanup_leaves_existing_dock_entries_unchanged():
    prefs = {"persistent-apps": [_dock_app("chrome-pinned", "com.google.Chrome")]}
    baseline = {"persistent-apps": {"chrome-pinned"}, "persistent-others": set(), "recent-apps": set()}

    assert app._remove_new_chrome_dock_entries(prefs, baseline) is False
    assert prefs["persistent-apps"][0]["GUID"] == "chrome-pinned"


def test_live_cleanup_keeps_one_new_chrome_entry_until_shutdown():
    baseline = {"persistent-apps": set(), "persistent-others": set(), "recent-apps": set()}
    prefs = {
        "persistent-apps": [_dock_app("chrome-new", "com.google.Chrome")],
        "persistent-others": [],
        "recent-apps": [
            _dock_app("chrome-extra-1", "com.google.Chrome"),
            _dock_app("chrome-extra-2", "com.google.Chrome"),
        ],
    }

    assert app._remove_new_chrome_dock_entries(prefs, baseline, keep_one=True) is True
    remaining = [
        (key, item["GUID"])
        for key in baseline
        for item in prefs.get(key, [])
        if item.get("tile-data", {}).get("bundle-identifier") == "com.google.Chrome"
    ]
    assert len(remaining) == 1
    assert remaining[0][0] == "recent-apps"

    assert app._remove_new_chrome_dock_entries(prefs, baseline, keep_one=False) is True
    assert all(not prefs.get(key) for key in baseline)
