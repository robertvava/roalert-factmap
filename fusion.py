import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from sources import ALERT, AIR, RUMOR, Article, normalize

GEO = Path(__file__).parent / "public" / "counties.geojson"
COUNTIES = {f["properties"]["code"]: f["properties"] for f in json.loads(GEO.read_text())["features"]}
NAMES = dict(zip(
    ("RO-AB RO-AR RO-AG RO-BC RO-BH RO-BN RO-BT RO-BR RO-BV RO-BZ RO-CL RO-CS RO-CJ RO-CT "
     "RO-CV RO-DB RO-DJ RO-GL RO-GR RO-GJ RO-HR RO-HD RO-IL RO-IS RO-IF RO-MM RO-MH RO-B "
     "RO-MS RO-NT RO-OT RO-PH RO-SJ RO-SM RO-SB RO-SV RO-TR RO-TM RO-TL RO-VL RO-VS RO-VN").split(),
    ("Alba|Arad|Argeș|Bacău|Bihor|Bistrița-Năsăud|Botoșani|Brăila|Brașov|Buzău|Călărași|"
     "Caraș-Severin|Cluj|Constanța|Covasna|Dâmbovița|Dolj|Galați|Giurgiu|Gorj|Harghita|Hunedoara|"
     "Ialomița|Iași|Ilfov|Maramureș|Mehedinți|București|Mureș|Neamț|Olt|Prahova|Sălaj|Satu Mare|"
     "Sibiu|Suceava|Teleorman|Timiș|Tulcea|Vâlcea|Vaslui|Vrancea").split("|"),
))
COUNTY_PATTERN = {
    code: re.compile(r"(?<![\w-])" + re.escape(normalize(name)).replace(r"\-", r"[ -]") + r"(?![\w-])")
    for code, name in NAMES.items()
}
PLACES = {
    "Baia Mare": (47.6567, 23.5850, "RO-MM"),
    "Sighetu Marmației": (47.9286, 23.8860, "RO-MM"),
    "Cluj-Napoca": (46.7712, 23.6236, "RO-CJ"),
    "Aleșd": (47.0572, 22.3978, "RO-BH"),
    "Bistrița": (47.1310, 24.4970, "RO-BN"),
    "Alba Iulia": (46.0670, 23.5700, "RO-AB"),
    "Sibiu": (45.7983, 24.1256, "RO-SB"),
}
ISSUED = re.compile(r"\b(?:transmis\w*|emis\w*|primit\w*|extins\w*|alertat\w*|activat\w*|trimis\w*)\b")
NEGATED_ALERT = re.compile(
    r"\b(?:nu (?:a[u]?|s-a[u]?) (?:fost )?(?:mai )?(?:transmis\w*|emis\w*|primit\w*|activat\w*|trimis\w*)"
    r"|nu (?:se confirma|a fost confirmat\w*)[^.;]{0,30}(?:alerta|transmiterea))\b"
)
TEST = re.compile(r"\b(?:simulare|exercitiu|testare|mesaj de test|aniversare)\b")
FIRE_CAUSE = re.compile(r"\b(?:provocat\w*|cauzat\w*|din cauza|a cazut peste|prabusit\w* peste)\b")
DENIAL = re.compile(r"\b(?:fals\w*|dezmin\w*|nu (?:exista|se confirma|a fost provocat\w*)|dezinform\w*)\b")
HEDGE = re.compile(r"\b(?:posibil\w*|presupus\w*|ar fi|neverificat\w*|suspect\w*|zvon\w*)\b")
AUTHORITY = re.compile(
    r"\b(?:mapn|ministerul apararii|igsu|isu|inspectorat\w*(?: general)? pentru situatii de urgenta"
    r"|statul major al fortelor aeriene|ministerul afacerilor interne|mai (?:avertizeaza|spune))\b"
)
TACTICAL = re.compile(
    r"\b(?:kilometr\w*|radar|f-?16|la (?:nord|sud|est|vest) de|in evolutie|baza aeriana"
    r"|traiector\w*|intercept\w*|survol\w*|urmarit de aviati\w*)\b"
)


@dataclass(frozen=True)
class Evidence:
    article: Article
    key: tuple[str, str]
    stance: str
    attributed: bool


def counties_in(text):
    return {code for code, pattern in COUNTY_PATTERN.items() if pattern.search(text)}


def sentences(item):
    return [part.strip() for paragraph in (item.title, *item.text)
            for part in re.split(r"(?<=[.!?;])\s+|\n+", paragraph) if part.strip()]


def extract(item):
    claims = {}
    spots = set()
    blocks = sentences(item)
    for index, raw in enumerate(blocks):
        text = normalize(raw)
        context = normalize(" ".join(blocks[max(0, index - 1):index + 1]))
        attribution = bool(AUTHORITY.search(text))
        if ALERT.search(text) and ISSUED.search(text) and not TEST.search(text):
            if re.search(r"\b(?:se vor|urmeaza sa|ar putea fi) (?:transmis\w*|emis\w*)\b", text):
                continue
            activation = ISSUED.search(text)
            alert = ALERT.search(text)
            end = max(activation.end(), alert.end())
            scope = text[:end] + re.split(r"\b(?:privind|din cauza|in urma|la aproximativ|la peste)\b", text[end:], 1)[0]
            # No pins from detection, flight or interception clauses.
            if TACTICAL.search(scope):
                scope = re.split(r"\b(?:initial|ulterior|si transmis|mesaje ro[\s-]*alert)\b", scope)[-1]
                if TACTICAL.search(scope):
                    continue
            places = counties_in(scope)
            stance = "deny" if NEGATED_ALERT.search(text) else "support"
            for name, (*_, code) in PLACES.items():
                if name == NAMES[code] and re.search(r"\bjudet\w*\b", scope):
                    continue
                if re.search(r"(?<![\w-])" + re.escape(normalize(name)) + r"(?![\w-])", scope):
                    places.add(code)
                    if stance == "support":
                        spots.add(name)
            for code in places:
                key = ("alert", code)
                claims[key, stance] = claims.get((key, stance), False) or attribution

        if RUMOR.search(text) and re.search(r"\bdron\w*\b", text) and FIRE_CAUSE.search(text):
            places = counties_in(text)
            stance = "deny" if DENIAL.search(text) else "mention" if HEDGE.search(text) else "support"
            if index + 1 < len(blocks) and re.match(
                r"^(?:informatia (?:este|e) falsa|nu exista nicio drona)", normalize(blocks[index + 1])
            ):
                stance = "deny"
            for code in places:
                key = ("fire", code)
                claims[key, stance] = claims.get((key, stance), False) or bool(AUTHORITY.search(context))
    for key, stance in list(claims):
        if key[0] == "fire" and stance == "support" and (key, "deny") in claims:
            del claims[key, stance]
    return [Evidence(item, key, stance, attributed) for (key, stance), attributed in claims.items()], spots


def result(group):
    assert group
    poles = {
        stance: [ev for ev in group if ev.stance == stance]
        for stance in ("support", "deny")
    }
    primary = {stance for stance, items in poles.items() if any(x.article.role == "official" for x in items)}
    relayed = {
        stance for stance, items in poles.items()
        if len({x.article.source for x in items if x.attributed}) >= 2
    }
    if len(primary) == 2:
        return "disputed", None, "Sursele oficiale verificate oferă răspunsuri incompatibile."
    if primary:
        return "confirmed", next(iter(primary)), "Există o declarație oficială directă."
    if poles["support"] and poles["deny"]:
        return "disputed", None, "Sursele se contrazic; nu am găsit o declarație oficială directă."
    if len(relayed) == 1:
        return "confirmed", next(iter(relayed)), (
            "Cel puțin două publicații atribuie acest fapt autorităților. "
            "Pot cita aceeași declarație; comunicatul original nu a fost verificat."
        )
    return "unverified", None, "Nu există încă suficiente dovezi pentru această afirmație."


def citation(ev):
    item = ev.article
    return {
        "source": item.source, "url": item.url, "role": item.role, "position": ev.stance,
        "published": item.published.isoformat() if item.published else None, "day": str(item.day),
        "observed": item.observed.isoformat(),
    }


def summarize(day, confirmed_alerts, denied_fires):
    summary = []
    if confirmed_alerts:
        summary.append({
            "text": "Pentru " + str(day) + ", sursele de mai jos confirmă transmiterea unor mesaje "
                    "RO-ALERT în zone din județele: " + ", ".join(NAMES[x] for x in confirmed_alerts) + ". "
                    "Aceasta nu dovedește că avertizarea a acoperit întregul județ sau că mai este activă.",
            "claim_ids": [f"alert:{x}" for x in confirmed_alerts],
        })
    for code in denied_fires:
        summary.append({
            "text": f"Dovezile oficiale contrazic afirmația că o dronă a provocat un incendiu în {NAMES[code]}.",
            "claim_ids": [f"fire:{code}"],
        })
    return summary


def assemble(items, day):
    groups = defaultdict(list)
    extracted = {}
    for item in items:
        if item.day != day:
            continue
        evidence, places = extract(item)
        extracted[item.url] = (item, evidence, places)
        for ev in evidence:
            groups[ev.key].append(ev)

    rows = {}
    confirmed_alerts, denied_fires = [], []
    for key, values in sorted(groups.items()):
        kind, code = key
        status, winner, reason = result(values)
        direct = any(x.article.role == "official" and x.stance == winner for x in values)
        if kind == "alert" and status == "confirmed" and winner == "support":
            confirmed_alerts.append(code)
        if kind == "fire" and status == "confirmed" and winner == "deny" and direct:
            denied_fires.append(code)
        rows[key] = {
            "id": ":".join(key), "kind": kind, "county": code, "name": NAMES[code],
            "text": (f"Mesaj RO-ALERT transmis în zone din {NAMES[code]}"
                     if kind == "alert" else f"Afirmația că o dronă a provocat un incendiu în {NAMES[code]}"),
            "status": "contradicted" if winner == "deny" and direct else status,
            "winner": winner, "direct": direct, "reason": reason,
            "evidence": [citation(ev) for ev in sorted(values, key=lambda ev: ev.article.role != "official")],
        }

    articles = []
    for item, evidence, places in sorted(
        extracted.values(), key=lambda entry: entry[0].published or entry[0].observed, reverse=True
    ):
        checks = []
        for ev in evidence:
            row = rows[ev.key]
            verdict = row["status"]
            if ev.stance == "mention":
                verdict = "unverified"
            elif row["winner"] == ev.stance:
                verdict = "confirmed"
            elif row["winner"]:
                verdict = "contradicted" if row["direct"] else "disputed"
            checks.append(dict(id=row["id"], status=verdict, position=ev.stance))
        strongest = next((s for s in ("contradicted", "disputed", "unverified") if any(
            c["status"] == s for c in checks
        )), "confirmed" if checks else "unverified")
        counties = sorted({ev.key[1] for ev in evidence if ev.key[1] in COUNTIES})
        markers = [{"label": name, "point": list(PLACES[name][:2])} for name in sorted(places)]
        covered = {PLACES[name][2] for name in places}
        markers.extend({"label": NAMES[code], "point": COUNTIES[code]["point"]}
                       for code in counties if code not in covered)
        title = item.title
        if TACTICAL.search(normalize(title)):
            title = "Relatare despre avertizările RO-ALERT" if evidence else "Relatare despre incident"
        if item.role == "official" and title == item.source:
            title = "Precizare către populație"
        articles.append({
            **citation(Evidence(item, ("", ""), "", False)), "title": title,
            "status": strongest, "checks": checks, "markers": markers,
        })
    return {
        "day": str(day) if day else None, "narrative": summarize(day, confirmed_alerts, denied_fires),
        "articles": articles, "claims": list(rows.values()),
        "alert_counties": [row for row in rows.values() if row["kind"] == "alert" and row["winner"] != "deny"],
    }
