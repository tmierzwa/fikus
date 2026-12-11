"""Pobieranie źródeł: łączny limit czasu, limit rozmiaru, ponowna próba i tempo zapytań (bez sieci)."""
import re
import threading
import time
import urllib.error

import pytest

from fikus import cytaty, zmiany


class _Response:
    def __init__(self, chunks, delay=0.0, ctype="text/html"):
        self._chunks = list(chunks)
        self._delay = delay
        self.headers = {"Content-Type": ctype}

    def read1(self, n):
        time.sleep(self._delay)
        return self._chunks.pop(0) if self._chunks else b""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Opener:
    """Kolejne wywołania open zwracają kolejne odpowiedzi albo zgłaszają kolejne wyjątki."""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = 0
        self.requests = []
        self.times = []

    def open(self, req, timeout):
        self.calls += 1
        self.requests.append(req)
        self.times.append(time.monotonic())
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture(autouse=True)
def _fresh_queue(monkeypatch):
    """Każdy test zaczyna z pustą kolejką do serwerów i bez odstępów dla example.org."""
    monkeypatch.setattr(cytaty, "_next_slot", {})
    monkeypatch.setattr(cytaty, "MIN_INTERVAL", {})


def _too_many(retry_after=None):
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    return urllib.error.HTTPError("https://example.org/a", 429, "Too Many Requests", headers, None)


@pytest.fixture
def opener(monkeypatch):
    def install(*results):
        o = _Opener(*results)
        monkeypatch.setattr(cytaty.urllib.request, "build_opener", lambda *a: o)
        return o
    return install


def test_slow_server_hits_total_timeout(opener):
    drip = lambda: _Response([b"x"] * 1000, delay=0.02)   # noqa: E731
    o = opener(drip(), drip())
    start = time.monotonic()
    with pytest.raises(TimeoutError, match="trwa ponad"):
        cytaty.fetch_bytes("https://example.org/a", {}, 1024 * 1024, timeout=0.1)
    assert o.calls == 1                         # po łącznym limicie czasu bez ponownej próby
    assert time.monotonic() - start < 2


def test_network_error_is_retried_once(opener):
    o = opener(urllib.error.URLError(ConnectionResetError()), _Response([b"abc", b"def"]))
    body, ctype = cytaty.fetch_bytes("https://example.org/a", {}, 100, timeout=5)
    assert (body, ctype, o.calls) == (b"abcdef", "text/html", 2)


def test_client_error_and_bad_redirect_are_not_retried(opener):
    o = opener(urllib.error.HTTPError("https://example.org/a", 404, "Not Found", {}, None))
    with pytest.raises(urllib.error.HTTPError):
        cytaty.fetch_bytes("https://example.org/a", {}, 100, timeout=5)
    o = opener(urllib.error.URLError("przekierowanie poza https: http://example.org/b"))
    with pytest.raises(urllib.error.URLError):
        cytaty.fetch_bytes("https://example.org/a", {}, 100, timeout=5)
    assert o.calls == 1


def test_size_limit_is_kept(opener):
    opener(_Response([b"x" * 60, b"x" * 60]))
    with pytest.raises(ValueError, match="ponad"):
        cytaty.fetch_bytes("https://example.org/a", {}, 100, timeout=5)


def test_fetch_text_uses_limits_and_caches(opener, monkeypatch, tmp_path):
    monkeypatch.setattr(cytaty, "CACHE", tmp_path)
    o = opener(_Response([b"<p>Ala &amp; kot</p>"]))
    assert "Ala & kot" in cytaty.fetch_text("https://example.org/strona")
    assert "Ala & kot" in cytaty.fetch_text("https://example.org/strona")   # z pamięci
    assert o.calls == 1
    assert (tmp_path / "indeks.tsv").read_text().count("\n") == 1


def test_xml_attributes_and_page_links_are_quotable_without_splitting_text():
    xsd = '<?xml version="1.0"?><xsd:element name="KodFormularza"><xsd:attribute fixed="JPK_PKPIR (3)"/>' \
          '<xsd:documentation>Nagłówek JPK_PKPIR</xsd:documentation></xsd:element>'
    assert cytaty._is_xml(xsd.encode(), "application/octet-stream")
    text = cytaty.markup_text(xsd, xml=True)
    assert cytaty.quote_in("JPK_PKPIR (3)", text) and cytaty.quote_in("Nagłówek JPK_PKPIR", text)
    page = '<p>Struktura (<a href="/attachment/abc" class="x">JPK_V7M(3) w formacie XSD</a>) obowiązuje</p>'
    assert not cytaty._is_xml(b"<!DOCTYPE html><html>", "text/html")
    text = cytaty.markup_text(page, xml=False)
    assert cytaty.quote_in("Struktura (JPK_V7M(3) w formacie XSD) obowiązuje", text)   # link nie rozdziela
    assert cytaty.quote_in("/attachment/abc", text) and "class" not in text


def test_cache_key_depends_on_text_format(monkeypatch):
    a = cytaty._cache_path("https://example.org/a")
    monkeypatch.setattr(cytaty, "TEXT_FORMAT", cytaty.TEXT_FORMAT + 1)
    assert cytaty._cache_path("https://example.org/a") != a


def test_only_https_is_fetched(opener):
    o = opener(_Response([b"127.0.0.1 localhost"]))
    for url in ("file:///etc/hosts", "http://example.org/a", "ftp://example.org/a"):
        with pytest.raises(ValueError, match="https"):
            cytaty.fetch_bytes(url, {}, 100, timeout=5)
    assert o.calls == 0


def test_retry_shares_the_total_deadline(monkeypatch):
    class _Slow(_Opener):
        timeouts: list[float] = []

        def open(self, req, timeout):
            self.timeouts.append(timeout)
            if not self.calls:
                time.sleep(0.3)             # pierwsza próba zużywa część limitu
            return super().open(req, timeout)
    o = _Slow(urllib.error.URLError(ConnectionResetError()), _Response([b"ok"]))
    monkeypatch.setattr(cytaty.urllib.request, "build_opener", lambda *a: o)
    assert cytaty.fetch_bytes("https://example.org/a", {}, 100, timeout=1.0)[0] == b"ok"
    assert o.timeouts[0] > 0.9 and o.timeouts[1] < 0.75


def test_cache_write_failure_leaves_no_temporary_file(opener, monkeypatch, tmp_path):
    monkeypatch.setattr(cytaty, "CACHE", tmp_path)
    opener(_Response([b"<p>tekst</p>"]))

    def broken(*a):
        raise OSError("dysk pełny")
    monkeypatch.setattr(cytaty.os, "replace", broken)
    with pytest.raises(OSError):
        cytaty.fetch_text("https://example.org/strona")
    assert list(tmp_path.glob("*.tmp")) == []


def test_user_agent_names_app_version_and_contact(opener, monkeypatch, tmp_path):
    monkeypatch.delenv("FIKUS_KONTAKT", raising=False)
    assert re.fullmatch(r"fikus/\S+ \(https://github\.com/tmierzwa/fikus; https://github\.com/tmierzwa/fikus/issues\)",
                        cytaty.user_agent())
    monkeypatch.setenv("FIKUS_KONTAKT", "kontakt@example.org")
    ua = cytaty.user_agent()
    assert ua.endswith("(https://github.com/tmierzwa/fikus; kontakt@example.org)")
    monkeypatch.setattr(cytaty, "CACHE", tmp_path)
    o = opener(_Response([b"<p>tekst</p>"]), _Response([b'{"references": {}}'], ctype="application/json"))
    cytaty.fetch_text("https://example.org/strona")
    zmiany.fetch_act("DU/2025/1")
    assert [r.get_header("User-agent") for r in o.requests] == [ua] * 2


def test_requests_to_rate_limited_host_are_spaced_across_threads(opener, monkeypatch):
    monkeypatch.setattr(cytaty, "MIN_INTERVAL", {"example.org": 0.2})
    o = opener(*(_Response([b"ok"]) for _ in range(4)))
    threads = [threading.Thread(target=cytaty.fetch_bytes, args=("https://example.org/a", {}, 100, 5))
               for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    times = sorted(o.times)
    assert len(times) == 3
    assert all(b - a >= 0.19 for a, b in zip(times, times[1:]))
    start = time.monotonic()
    cytaty.fetch_bytes("https://example.net/a", {}, 100, timeout=5)   # inny serwer nie czeka
    assert time.monotonic() - start < 0.1


def test_queue_wait_counts_toward_total_timeout(opener, monkeypatch):
    monkeypatch.setattr(cytaty, "MIN_INTERVAL", {"example.org": 5.0})
    o = opener(_Response([b"ok"]), _Response([b"ok"]))
    cytaty.fetch_bytes("https://example.org/a", {}, 100, timeout=1)
    start = time.monotonic()
    with pytest.raises(TimeoutError, match="kolejka"):
        cytaty.fetch_bytes("https://example.org/b", {}, 100, timeout=1)
    assert o.calls == 1 and time.monotonic() - start < 0.1


def test_too_many_requests_waits_for_retry_after(opener):
    o = opener(_too_many("1"), _Response([b"ok"]))
    assert cytaty.fetch_bytes("https://example.org/a", {}, 100, timeout=5)[0] == b"ok"
    assert o.calls == 2 and 0.95 <= o.times[1] - o.times[0] < 2
    assert cytaty._next_slot["example.org"] >= o.times[0] + 0.95    # wstrzymane także inne wątki


def test_too_many_requests_beyond_total_timeout_is_not_retried(opener):
    o = opener(_too_many("30"), _Response([b"ok"]))
    start = time.monotonic()
    with pytest.raises(TimeoutError, match="429"):
        cytaty.fetch_bytes("https://example.org/a", {}, 100, timeout=2)
    assert o.calls == 1 and time.monotonic() - start < 0.5


def test_retry_after_formats():
    assert cytaty._retry_after(_too_many("7")) == 7
    assert cytaty._retry_after(_too_many()) == cytaty.RETRY_AFTER_DEFAULT
    assert cytaty._retry_after(_too_many("jutro")) == cytaty.RETRY_AFTER_DEFAULT
    assert cytaty._retry_after(_too_many("Thu, 01 Jan 2015 00:00:00 GMT")) == 0
    later = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(time.time() + 60))
    assert 55 < cytaty._retry_after(_too_many(later)) <= 60


_PRZERWA = "<html><title>Przerwa serwisowa - biznes.gov.pl</title><p>Prace serwisowe</p>" \
           "<p>Strona Biznes.gov.pl jest czasowo niedostępna.</p></html>"


def test_maintenance_page_is_an_error_and_is_not_cached(opener, monkeypatch, tmp_path):
    monkeypatch.setattr(cytaty, "CACHE", tmp_path)
    o = opener(_Response([_PRZERWA.encode()]), _Response(["<p>Limit wynosi 100 zł</p>".encode()]))
    with pytest.raises(ValueError, match="przerwy serwisowej"):
        cytaty.fetch_text("https://example.org/strona")
    assert cytaty.cached_text("https://example.org/strona") is None
    assert "Limit wynosi" in cytaty.fetch_text("https://example.org/strona")   # po przerwie
    assert o.calls == 2


def test_cached_maintenance_page_is_dropped(opener, monkeypatch, tmp_path):
    monkeypatch.setattr(cytaty, "CACHE", tmp_path)
    p = cytaty._cache_path("https://example.org/strona")
    p.write_text(cytaty.markup_text(_PRZERWA, xml=False), encoding="utf-8")   # zapis sprzed tej zmiany
    assert cytaty.cached_text("https://example.org/strona") is None and not p.exists()
    o = opener(_Response(["<p>Limit wynosi 100 zł</p>".encode()]))
    assert "Limit wynosi" in cytaty.fetch_text("https://example.org/strona")
    assert o.calls == 1


def test_long_page_mentioning_maintenance_is_content():
    page = "Ulga na start | Biznes.gov.pl " + "Treść poradnika. " * 500 + "W razie przerwy serwisowej złóż wniosek później."
    assert not cytaty._is_maintenance(page)
    assert cytaty._is_maintenance(cytaty.markup_text(_PRZERWA, xml=False))


def test_full_layout_maintenance_page_is_recognised_by_title():
    page = "<html><title>Prace serwisowe | Biznes.gov.pl - Serwis informacyjno-usługowy</title>" \
           "<p>Strona Biznes.gov.pl jest czasowo niedostępna.</p>" + "<p>Menu serwisu</p>" * 2000 + "</html>"
    text = cytaty.markup_text(page, xml=False)
    assert len(text) > cytaty._MAINTENANCE_MAX and cytaty._is_maintenance(text)
    psz = "<p>Informacja</p><p>Serwis jest niedostępny z powodu zaplanowanych działań.</p>"
    assert cytaty._is_maintenance(cytaty.markup_text(psz, xml=False))
