"""Raisons des refus des sources, résumées par catégorie (services/arr_why.py)."""

from app.services import arr_why


def test_each_source_counts_once_under_its_main_reason():
    def r(title, *reasons, **kw):
        return {"title": title, "rejections": list(reasons), **kw}

    found = [
        r("Le.Meurtre.S01.MULTi", "Unknown Series"),
        r("Doc.VOSTFR.1080p", "12.0 GB is larger than maximum allowed 6.0 GB", "Custom Formats VOSTFR have score -10000 below Movie's profile minimum 0"),
        r("Doc.1080p", "French is wanted, but found English"),
        r("Doc.MULTi.2160p", "WEBRip-2160p is not wanted in profile", "30 GB is larger than maximum allowed 9 GB"),
        r("Doc.MULTi.1080p", "12.0 GB is larger than maximum allowed 6.0 GB"),
        r("Doc.MULTi.720p", "3.5 GB is smaller than minimum allowed 3.8 GB"),
        r("Doc.MULTi.x264", "Release is blocklisted"),
        r("Doc.MULTi.old", {"reason": "x", "message": "Not enough seeders: 0. Minimum seeders: 1"}),
        r("Doc.MULTi.same", "Existing file on disk has a equal or higher Custom Format score: 1100"),
        r("Doc.MULTi.cf", "Custom Formats Bad have score -50 below Movie's profile minimum 0"),
        r("Doc.MULTi.wait", "Waiting for better quality release", temporarilyRejected=True),
        r("Doc.MULTi.what", "Something new"),
        r("Doc.MULTi.good", approved=True),
    ]
    s = arr_why.summary(found)
    assert (s["total"], s["accepted"]) == (13, 1)
    assert s["counts"] == {"language": 2, "unknown": 1, "quality": 1, "too_big": 1, "too_small": 1, "blocklisted": 1, "seeders": 1,
                           "have": 1, "score": 1, "delay": 1, "other": 1}
    assert list(s["counts"])[0] == "language"  # la plus fréquente d'abord
