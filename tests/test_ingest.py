from soundify.ingest import runner, sources


def test_ingest_modules_import_and_blacklist():
    assert set(sources.SOURCES) == {"originals", "wikimedia", "nasa", "internet_archive"}
    assert "pixabay.com" in sources.BLACKLIST_HOSTS and "myinstants.com" in sources.BLACKLIST_HOSTS


def _page(short, url=""):
    return {"pageid": 1, "title": "File:Test.ogg", "imageinfo": [{"mime": "application/ogg", "size": 1000,
            "url": "https://upload.wikimedia.org/x.ogg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:Test.ogg",
            "extmetadata": {"LicenseShortName": {"value": short}, "LicenseUrl": {"value": url}, "Artist": {"value": "<a href='//x'>Bob</a>"}}}]}


def test_commons_license_rules():
    assert sources._commons_candidate(_page("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/")) is None
    c = sources._commons_candidate(_page("CC0", "https://creativecommons.org/publicdomain/zero/1.0/"))
    assert c.license == "CC0-1.0" and c.force_quarantine is None and c.license_proof["extmetadata"]
    pd = sources._commons_candidate(_page("Public domain"))
    assert pd.license == "PD" and pd.force_quarantine       # domaine public générique → quarantaine
