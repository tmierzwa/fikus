"""Ładowanie danych z YAML i zapytania na dzień X."""
from __future__ import annotations

import calendar
from datetime import date
from pathlib import Path

import yaml

from .model import Parameter, Profile, profile_values
from .widok import asks_deadline, id_hits, matches_query, query_score, shape

_REPO_DATA = Path(__file__).resolve().parents[2] / "data"   # kopia robocza repozytorium
_PKG_DATA = Path(__file__).resolve().parent / "data"        # paczka zainstalowana z wheel
DATA = _PKG_DATA if (_PKG_DATA / "parameters").is_dir() else _REPO_DATA   # dane paczki mają pierwszeństwo


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader, który odrzuca powtórzony klucz w mapie (safe_load bierze po cichu ostatni)."""


def _no_duplicates(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise ValueError(f"powtórzony klucz {key!r} w {node.start_mark.name}, wiersz {key_node.start_mark.line + 1}")
        seen.add(key)
    return loader.construct_mapping(node, deep=deep)


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)


def load_yaml(f: Path):
    return yaml.load(f.read_text(encoding="utf-8"), Loader=_StrictLoader)


class Store:
    """Wszystkie parametry i profile wczytane z YAML. Błąd w danych zatrzymuje start serwera."""

    def __init__(self, data_dir: Path = DATA):
        self.params: dict[str, Parameter] = {}
        for f in sorted((data_dir / "parameters").glob("*.yaml")):
            for raw in load_yaml(f) or []:
                p = Parameter.model_validate(raw)
                if p.id in self.params:
                    raise ValueError(f"zduplikowany parametr {p.id} ({f.name})")
                self.params[p.id] = p
        self._check_rule_refs()
        for required in ("kalendarz.dni_wolne", "zasada.przesuniecie_terminu"):   # potrzebne w deadlines()
            if required not in self.params:
                raise ValueError(f"w danych brakuje parametru {required}")
        raw_profiles = load_yaml(data_dir / "profiles.yaml")
        self.profiles = {r["id"]: Profile.model_validate(r) for r in raw_profiles}

    def _check_rule_refs(self) -> None:
        for p in self.params.values():
            if p.kind != "rule":
                continue
            for v in p.versions:
                for step in v.value["steps"]:
                    for ref in step.get("uses", []):
                        if ref not in self.params:
                            raise ValueError(f"{p.id}: krok odwołuje się do nieznanego parametru {ref}")
        for p in self.params.values():
            for v in p.versions:
                for ref in v.see_also:
                    if ref == p.id or ref not in self.params:
                        raise ValueError(f"{p.id}: odsyłacz do nieznanego parametru {ref}")

    def get(self, pid: str, d: date) -> dict:
        """Wersja parametru obowiązująca w dniu d albo found=False z powodem."""
        p = self.params[pid]
        v = p.at(d)
        if v is None:
            return {"id": pid, "found": False, "reason": f"brak wersji obowiązującej {d}"}
        return {
            "id": pid, "found": True, "name": p.name, "unit": p.unit, "value": v.value,
            "valid_from": str(v.valid_from), "valid_to": str(v.valid_to) if v.valid_to else None,
            "sources": [s.model_dump(mode="json", exclude_none=True) for s in v.sources],
            "confidence": v.confidence(),
            "verification": v.verification.model_dump(mode="json", exclude_none=True),
            "note": v.note,
            "not_covered": v.not_covered, "see_also": v.see_also,
        }

    def _profile(self, profile_id: str) -> dict[str, str]:
        """Pola profilu do wybierania parametrów. Nieznany profil to błąd: serwer sprawdza go wcześniej."""
        if profile_id not in self.profiles:
            raise ValueError(f"nieznany profil {profile_id!r} (znane: {', '.join(sorted(self.profiles))})")
        return self.profiles[profile_id].as_dict()

    def for_profile(self, profile_id: str, d: date) -> list[dict]:
        """Parametry, których applies_to pasuje do profilu, w wersji na dzień d."""
        prof = self._profile(profile_id)
        return [self.get(p.id, d) for p in self.params.values() if p.matches(prof)]

    def changes(self, since: date) -> list[dict]:
        """Wersje sprawdzone (checked_at) w dniu since lub później, od najnowszych."""
        out = []
        for p in self.params.values():
            for v in p.versions:
                if v.verification.checked_at >= since:
                    out.append({"id": p.id, "valid_from": str(v.valid_from),
                                "checked_at": str(v.verification.checked_at), "value": v.value,
                                "confidence": v.confidence()["level"]})
        return sorted(out, key=lambda x: x["checked_at"], reverse=True)

    # --- Wyszukiwanie i poziomy szczegółowości (decyzje z 28 listopada 2026 r.) ------------

    def view(self, pid: str, d: date, detail: str = "full") -> dict:
        """Wersja na dzień d na wybranym poziomie szczegółowości (index, summary, standard, full)."""
        if detail == "index":
            return self.index_entry(pid, d)
        return shape(self.get(pid, d), detail, self.params[pid].kind)

    def related(self, d: date) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
        """Powiązania wersji z dnia d: co parametr wskazuje (kroki zasady i odsyłacze) i które zasady
        używają go w krokach."""
        out: dict[str, list[str]] = {}
        back: dict[str, list[str]] = {pid: [] for pid in self.params}
        for p in self.params.values():
            v = p.at(d)
            uses = [r for step in v.value["steps"] for r in step.get("uses", [])] if v and p.kind == "rule" else []
            out[p.id] = list(dict.fromkeys(uses + (v.see_also if v else [])))
            for r in dict.fromkeys(uses):
                back[r].append(p.id)
        return out, back

    def index_entry(self, pid: str, d: date, links: tuple[dict, dict] | None = None) -> dict:
        """Spis: co to za parametr, okres wersji z dnia d i powiązania, bez wartości."""
        p = self.params[pid]
        v = p.at(d)
        related, used_by = links or self.related(d)
        return {"id": pid, "name": p.name, "kind": p.kind, "unit": p.unit, "found": v is not None,
                "valid_from": str(v.valid_from) if v else None,
                "valid_to": str(v.valid_to) if v and v.valid_to else None,
                "related": related[pid], "used_by": used_by[pid]}

    def search(self, *, ids: list[str] | None = None, query: str | None = None,
               kind: str | None = None, profile: dict[str, str] | None = None, partial: bool = False) -> list[str]:
        """Identyfikatory parametrów spełniających wszystkie podane filtry, posortowane."""
        out = []
        for pid in sorted(self.params):
            p = self.params[pid]
            if ids and pid not in ids:
                continue
            if kind is not None and p.kind != kind:
                continue
            if profile is not None and not p.matches(profile, partial):
                continue
            if query and not matches_query(query, pid, p.name):
                continue
            out.append(pid)
        if query and out:
            # Najlepiej dopasowane najpierw. Przy jednym albo dwóch słowach tylko najlepsze, przy dłuższym
            # zapytaniu także o jedno słowo gorsze (agent często dopisuje słowa, których nazwa nie ma).
            score = {pid: query_score(query, pid, self.params[pid].name) for pid in out}
            best, words = max(s for s, _ in score.values()), next(iter(score.values()))[1]
            floor = best if words <= 2 else best - 1
            # Przy remisie: więcej trafień w identyfikatorze, a przy pytaniu o termin najpierw terminy.
            deadline = asks_deadline(query)
            out = sorted((pid for pid in out if score[pid][0] >= floor),
                         key=lambda pid: (-score[pid][0], -id_hits(query, pid),
                                          not (deadline and self.params[pid].kind == "deadline")))
        return out

    def list_view(self, d: date, detail: str, **filters) -> list[dict]:
        """Parametry spełniające filtry search, na wybranym poziomie szczegółowości."""
        pids = self.search(**filters)
        if detail == "index":
            links = self.related(d)
            return [self.index_entry(pid, d, links) for pid in pids]
        return [self.view(pid, d, detail) for pid in pids]

    def changes_view(self, since: date, detail: str = "summary", ids: list[str] | None = None,
                     profile: dict[str, str] | None = None, partial: bool = False) -> list[dict]:
        """Jak changes, z filtrami; skrót bez wartości."""
        keep = set(self.search(ids=ids, profile=profile, partial=partial)) if (ids or profile is not None) else None
        out = [c for c in self.changes(since) if keep is None or c["id"] in keep]
        if detail != "full":
            out = [{k: v for k, v in c.items() if k != "value"} for c in out]
        return out

    def deadlines_year(self, prof: dict | None, year: int, partial: bool = False) -> dict:
        """Terminy całego roku miesiąc po miesiącu, dni wolne roku i wersje zasady przesunięcia w tym roku."""
        months = [self.deadlines_for(prof, year, m, partial) for m in range(1, 13)]
        return {"year": year, "month": None, "deadlines": self._group_months(m["deadlines"] for m in months),
                "non_working_days": [h for m in months for h in m["non_working_days"]],
                "calendar_found": all(m["calendar_found"] for m in months),
                "shift_rule": months[0]["shift_rule"],
                "shift_rule_changes": self._shift_changes(date(year, 1, 1), date(year, 12, 31))}

    @staticmethod
    def _group_months(per_month) -> list[dict]:
        """Ta sama wersja reguły z kolejnych miesięcy staje się jednym wpisem z listą miesięcy."""
        grouped: dict[tuple, dict] = {}
        for rules in per_month:
            for r in rules:
                key = (r["id"], r["valid_from"])
                if key in grouped:
                    grouped[key]["months"] += r["months"]
                else:
                    grouped[key] = r | {"months": list(r["months"])}
        return list(grouped.values())

    def history(self, pid: str, start: date, end: date | None, detail: str = "summary") -> list[dict]:
        """Wersje parametru, które obowiązują choćby jeden dzień w okresie od start do end (None: bez końca)."""
        p = self.params[pid]
        out = []
        for v in p.versions:
            if (end is not None and v.valid_from > end) or (v.valid_to is not None and v.valid_to < start):
                continue
            out.append(self.view(pid, v.valid_from, detail))
        return out

    def resolve_profile(self, profile_id: str | None, fields: dict[str, str | None]) -> tuple[dict | None, bool]:
        """Profil z identyfikatora albo z pól (także części z nich). Zwraca pola i to, czy profil jest częściowy."""
        given = {k: v for k, v in fields.items() if v is not None}
        if profile_id is not None and given:
            raise ValueError("podaj albo identyfikator profilu, albo pola profilu, nie jedno i drugie")
        if profile_id is not None:
            return self._profile(profile_id), False
        if not given:
            return None, False
        allowed = profile_values()
        for k, v in given.items():
            if k not in allowed:
                raise ValueError(f"nieznane pole profilu {k!r} (znane: {', '.join(allowed)})")
            if v not in allowed[k]:
                raise ValueError(f"pole {k} nie może mieć wartości {v!r} (dozwolone: {', '.join(allowed[k])})")
        return given, len(given) < len(allowed)

    def coverage(self) -> dict[str, dict[str, bool]]:
        """Dla każdej wartości pola profilu: czy jakiś parametr dotyczy osobno tej wartości."""
        used = {k: set() for k in profile_values()}
        for p in self.params.values():
            for k, values in p.applies_to.items():
                used[k].update(values)
        return {k: {v: v in used[k] for v in values} for k, values in profile_values().items()}

    def scope_warning(self, profile: dict | None) -> str | None:
        """Zdanie o wartościach pól, dla których dane nie mają osobnych parametrów."""
        if not profile:
            return None
        cov = self.coverage()
        missing = [f"{k}={v}" for k, v in profile.items() if not cov[k][v]]
        if not missing:
            return None
        return (f"Dane nie mają parametrów osobno dla {', '.join(missing)}: wynik ma tylko parametry wspólne, "
                "więc może nie obejmować wszystkiego, co dotyczy tej sytuacji.")

    def deadlines(self, profile_id: str, year: int, month: int) -> dict:
        """Reguły terminów przypadających w miesiącu i dni wolne tego miesiąca. Bez wyliczania dat."""
        return self.deadlines_for(self._profile(profile_id), year, month)

    def deadlines_for(self, prof: dict | None, year: int, month: int, partial: bool = False) -> dict:
        """Jak deadlines, dla pól profilu (także części z nich) albo bez profilu (wszystkie terminy)."""
        if not prof:                    # brak profilu albo pusty: wszystkie terminy
            prof, partial = {}, True
        d = date(year, month, 1)        # zły rok albo miesiąc: ValueError z datetime
        last = date(year, month, calendar.monthrange(year, month)[1])
        rules = []
        for p in self.params.values():
            if p.kind != "deadline" or not p.matches(prof, partial):
                continue
            # wszystkie wersje, które obowiązują choćby jeden dzień w tym miesiącu
            for v in p.versions:
                if v.valid_from > last or (v.valid_to is not None and v.valid_to < d):
                    continue
                if v.value.get("month", month) != month:
                    continue
                if "months" in v.value and month not in v.value["months"]:
                    continue
                rules.append({"id": p.id, "name": p.name, "day_of_month": v.value["day_of_month"],
                              "valid_from": str(v.valid_from),
                              "valid_to": str(v.valid_to) if v.valid_to else None,
                              "sources": [s.model_dump(mode="json", exclude_none=True) for s in v.sources],
                              "confidence": v.confidence()["level"]})
        for r in rules:
            r["months"] = [month]
        cal = self.params["kalendarz.dni_wolne"].at(d)
        holidays = [str(x) for x in (cal.value if cal else []) if str(x).startswith(f"{year}-{month:02d}")]
        return {"year": year, "month": month, "deadlines": rules,
                "non_working_days": holidays, "calendar_found": cal is not None,
                "shift_rule": self.get("zasada.przesuniecie_terminu", d),
                "shift_rule_changes": self._shift_changes(d, last)}

    def _shift_changes(self, start: date, end: date) -> list[dict]:
        """Wersje zasady przesunięcia, które zaczynają się po pierwszym dniu okresu, a przed jego końcem."""
        shift = self.params["zasada.przesuniecie_terminu"]
        return [self.get(shift.id, v.valid_from) for v in shift.versions if start < v.valid_from <= end]
