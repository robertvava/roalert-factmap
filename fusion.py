import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from sources import AIR_OBJECT, AIRSPACE, ALERT, RUMOR, Article, normalize, normalize_multilingual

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
BG_OBLASTS = {
    f["properties"]["code"]: f["properties"]
    for f in json.loads(GEO.with_name("bulgaria-oblasts.geojson").read_text(encoding="utf-8"))["features"]
}
BG_NAMES = (
    "Благоевград|Бургас|Варна|Велико Търново|Видин|Враца|Габрово|Добрич|Кърджали|"
    "Кюстендил|Ловеч|Монтана|Пазарджик|Перник|Плевен|Пловдив|Разград|Русе|"
    "Силистра|Сливен|Смолян|София-град|Софийска област|Стара Загора|Търговище|Хасково|Шумен|Ямбол"
).split("|")
BG_TOWNS = {
    "BG-03": (43.214, 27.914), "BG-02": (42.504, 27.462), "BG-05": (43.985, 22.872),
    "BG-08": (43.572, 27.828), "BG-15": (43.417, 24.617), "BG-16": (42.135, 24.745),
    "BG-18": (43.849, 25.954), "BG-19": (44.117, 27.267), "BG-22": (42.698, 23.322),
    "BG-24": (42.425, 25.634), "BG-04": (43.076, 25.618),
}
BG_ALIASES = {"BG-18": ("Rousse", "Russe"), "BG-02": ("Bourgas",),
              "BG-22": ("Sofia", "Sofiya", "София"), "BG-23": ("Sofia Province", "Sofia Oblast")}
BG_PLACE_PATTERN = {
    code: re.compile(r"(?<![\w-])(?:" + "|".join(
        re.escape(normalize_multilingual(name))
        for name in (BG_NAMES[int(code[-2:]) - 1], *BG_ALIASES.get(code, ()),
                     *((props["name"],) if code not in {"BG-22", "BG-23"} else ()))
    ) + r")(?![\w-])" + (r"(?! (?:province|oblast))" if code == "BG-22" else ""))
    for code, props in BG_OBLASTS.items()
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
BG_TACTICAL = re.compile(
    r"\b(?:радара?\w*|прослед\w*|прехва\w*|траектори\w*|километр\w*|"
    r"радари?|radars?|intercept\w*|track(?:ed|ing)|flight path|kilomet\w*)\b"
)
AIR_AUTHORITY = re.compile(
    r"\b(?:mapn|minister(?:ul|i|ului)? apararii|министерство(?:то)? на отбраната|мвр|"
    r"(?:bulgarian |romanian |serbian )?(?:ministry of defen[cs]e|defen[cs]e ministry))\b"
)
ATTRIBUTION_FOLLOWS = re.compile(r"\b(?:anuntat|anunta|precizat|transmis|potrivit|said|announced|съобщи)\b")
AIR_MOVEMENTS = {
    "lost": re.compile(r"\b(?:dispar\w*|pierdut\w*)\b[^.!?;]{0,50}\b(?:radar\w*|contactul|semnalul)\b"
                       r"|\b(?:lost (?:radar )?(?:contact|track)|disappeared (?:from|off) (?:the )?radar"
                       r"|изчезна\w* от радар\w*|загуб\w* (?:радарен )?контакт)\b"),
    "exit": re.compile(r"\b(?:iesit|iesise|iesi|parasit|parasi|paraseste|left|exited|излез\w*|напус\w*"
                       r"|disparut|disappeared|изчезна\w*)\b"),
    "entry": re.compile(r"\b(?:intrat|intra|patruns|patrunda|patrunde|trecut|entered|enter|crossed into|"
                        r"навляз\w*|навлез\w*|навлиза\w*|вляз\w*|влез\w*|премина\w*)\b"),
}
AIR_DESTINATIONS = {
    "BG": r"(?:bulgari\w*|bulgar\w*|българ\w*)",
    "RS": r"(?:serbi\w*|sarb\w*|serb\w*|сърб\w*)",
}
ROMANIAN_REGION = re.compile(r"\b(?:romani\w*|romanes\w*|national\w*|румън\w*|tara|tarii)\b")
ROMANIAN_EXIT = re.compile(
    r"^\s+(?:(?:din|from|от)\s+)?(?:the\s+)?"
    r"(?:romania|tara|румъния|(?:romanian|румънск\w*)\s+(?:airspace|въздушно(?:то)? пространство)"
    r"|spati\w* aerian\w* (?:national\w*|romanes\w*|(?:al |a )?(?:romaniei|tarii))|"
    r"airspace of romania)\b"
)
AIR_DENIAL = re.compile(r"\b(?:nu (?:ar fi |a |s-a |este adevarat|se confirma)|"
                        r"did not|never|deni(?:ed|es)|не (?:е|са|навляз\w*|вляз\w*)|отрече)\b")
AIR_UNCERTAIN = re.compile(r"\b(?:ar fi|ar putea|s-ar|e posibil sa|este posibil sa|"
                           r"posibil sa|nu exista confirmare|nu (?:a fost confirmat|se poate confirma)|"
                           r"may have|might have|could have|could|unconfirmed|no (?:evidence|confirmation)|"
                           r"възможно|може би|може да|вероятно|няма (?:данни|потвърждение)|не е потвърдено)\b")
OTHER_OBJECT = re.compile(r"\b(?:al doilea|a doua|second|втор\w*) (?:\w+ ){0,2}"
                          r"(?:obiect\w*|balon\w*|dron\w*|tinta|object\w*|balloon\w*|обект\w*)\b")
AIR_CLAIMS = {
    ("lost", "RO"): ("România", "Primul obiect nu a mai fost detectat de radare în România",
                     "The first object was no longer detected by radar in Romania"),
    ("exit", "RO"): ("România", "Primul obiect a părăsit spațiul aerian al României",
                     "The first object left Romanian airspace"),
    ("entry", "BG"): ("Bulgaria", "Primul obiect a intrat în spațiul aerian al Bulgariei",
                      "The first object entered Bulgarian airspace"),
    ("entry", "RS"): ("Serbia", "Primul obiect a intrat în spațiul aerian al Serbiei",
                      "The first object entered Serbian airspace"),
}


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


def airspace_claims(text):
    if OTHER_OBJECT.search(text) or not AIR_OBJECT.search(text):
        return
    for clause in re.split(r"(?<=,)\s+(?:dar|însă|insa|but|но)\s+", text):
        clause = clause.strip()
        for kind, pattern in AIR_MOVEMENTS.items():
            for movement in pattern.finditer(clause):
                before, after = clause[:movement.start()], clause[movement.end():]
                qualifiers = re.split(r"[,;]|\b(?:si|and|и)\b", before)[-1]
                stance = ("mention" if "?" in clause or AIR_UNCERTAIN.search(qualifiers) else
                          "deny" if AIR_DENIAL.search(qualifiers) else "support")
                if kind == "lost":
                    if (ROMANIAN_REGION.search(clause) or counties_in(clause)) and not any(
                        re.search(r"\b" + region + r"\b", after) for region in AIR_DESTINATIONS.values()
                    ):
                        yield (kind, "RO"), stance
                elif kind == "exit":
                    if ROMANIAN_EXIT.match(after):
                        if movement[0] in {"disparut", "disappeared"} or movement[0].startswith("изчезна"):
                            stance = "mention"
                        yield (kind, "RO"), stance
                else:
                    for code, region in AIR_DESTINATIONS.items():
                        if re.match(r"\s+(?:(?:in(?:to)?|over|в|над)\s+)?(?:the\s+)?"
                                    r"(?:spati\w* aerian\w* (?:al |a |din )?|airspace (?:of )?)?"
                                    + region + r"\b", after):
                            if AIR_UNCERTAIN.search(after):
                                yield (kind, code), "mention"
                            elif re.search(r"\b(?:e fals|is false|е невярно)\b", after):
                                yield (kind, code), "deny"
                            else:
                                yield (kind, code), stance


def extract(item):
    claims = {}
    spots = set()
    blocks = sentences(item)
    for index, raw in enumerate(blocks):
        multilingual = normalize_multilingual(raw)
        text = normalize(raw)
        context = normalize(" ".join(blocks[max(0, index - 1):index + 1]))
        attribution = bool(AUTHORITY.search(text))
        for key, stance in airspace_claims(multilingual):
            attributed = bool(AIR_AUTHORITY.search(multilingual))
            if not attributed and index + 1 < len(blocks):
                following = normalize_multilingual(blocks[index + 1])
                attributed = (not AIR_OBJECT.search(following) and bool(AIR_AUTHORITY.search(following))
                              and bool(ATTRIBUTION_FOLLOWS.search(following)))
            claims[key, stance] = claims.get((key, stance), False) or attributed
        if not (TACTICAL.search(text) or BG_TACTICAL.search(multilingual) or
                (AIR_OBJECT.search(multilingual) and (AIRSPACE.search(multilingual) or any(
                    pattern.search(multilingual) for pattern in AIR_MOVEMENTS.values()
                )))):
            spots.update(code for code, pat in BG_PLACE_PATTERN.items() if pat.search(multilingual)
                         and (code != "BG-12" or re.search(r"\b(?:българ\w*|bulgari\w*|област)\b", multilingual)))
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
        return "disputed", None, "Sursele oficiale verificate oferă răspunsuri incompatibile.", (
            "Verified official sources give conflicting accounts."
        )
    if primary:
        return "confirmed", next(iter(primary)), "Există o declarație oficială directă.", (
            "A direct official statement is available."
        )
    if poles["support"] and poles["deny"]:
        return "disputed", None, "Sursele se contrazic; nu am găsit o declarație oficială directă.", (
            "Sources disagree; we found no direct official statement."
        )
    if len(relayed) == 1:
        return "confirmed", next(iter(relayed)), (
            "Cel puțin două publicații atribuie acest fapt autorităților. "
            "Pot cita aceeași declarație; comunicatul original nu a fost verificat."
        ), (
            "At least two publications attribute this to the authorities. They may cite the same statement; "
            "the original release was not verified."
        )
    return "unverified", None, "Nu există încă suficiente dovezi pentru această afirmație.", (
        "There is not yet enough evidence for this claim."
    )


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
        counties = ", ".join(NAMES[x] for x in confirmed_alerts)
        summary.append({
            "text": "Pentru " + str(day) + ", sursele de mai jos confirmă transmiterea unor mesaje "
                    "RO-ALERT în zone din județele: " + counties + ". "
                    "Aceasta nu dovedește că avertizarea a acoperit întregul județ sau că mai este activă.",
            "text_en": f"On {day}, the sources below confirm that RO-ALERT messages were issued in parts "
                       f"of these counties: {counties}. This does not establish that the warning covered "
                       "the entire county or is still active.",
            "claim_ids": [f"alert:{x}" for x in confirmed_alerts],
        })
    for code in denied_fires:
        summary.append({
            "text": f"Dovezile oficiale contrazic afirmația că o dronă a provocat un incendiu în {NAMES[code]}.",
            "text_en": f"Official evidence contradicts the claim that a drone caused a fire in {NAMES[code]}.",
            "claim_ids": [f"fire:{code}"],
        })
    return summary


def prepare(item):
    evidence, places = extract(item)
    counties = sorted({ev.key[1] for ev in evidence if ev.key[1] in COUNTIES})
    markers = [{"label": name, "point": list(PLACES[name][:2])} for name in sorted(places & PLACES.keys())]
    markers.extend({"label": BG_NAMES[int(code[-2:]) - 1],
                    "point": list(BG_TOWNS.get(code, BG_OBLASTS[code]["point"]))}
                   for code in sorted(places & BG_OBLASTS.keys()))
    covered = {PLACES[name][2] for name in places & PLACES.keys()}
    markers.extend({"label": NAMES[code], "point": COUNTIES[code]["point"]}
                   for code in counties if code not in covered)
    title = item.title
    localized_title = {}
    if TACTICAL.search(normalize(title)) or BG_TACTICAL.search(normalize_multilingual(title)):
        title = "Relatare despre avertizările RO-ALERT" if evidence else "Relatare despre incident"
        localized_title["title_en"] = "Report on RO-ALERT warnings" if evidence else "Incident report"
    if item.role == "official" and title == item.source:
        title = "Precizare către populație"
        localized_title["title_en"] = "Public advisory"
    return {
        **citation(Evidence(item, ("", ""), "", False)), "title": title, **localized_title,
        "markers": markers,
        "evidence": [{"key": list(ev.key), "stance": ev.stance, "attributed": ev.attributed} for ev in evidence],
    }


def assemble(items, day):
    return assemble_records({item.url: prepare(item) for item in items if item.day == day}.values(), day)


def assemble_records(records, day, superseded=()):
    groups = defaultdict(list)
    extracted = []
    for row in records:
        item = Article(row["source"], row["role"], row["title"], row["url"],
                       datetime.fromisoformat(row["published"]) if row["published"] else None,
                       date.fromisoformat(row["day"]), datetime.fromisoformat(row["observed"]), ())
        evidence = [Evidence(item, tuple(ev["key"]), ev["stance"], ev["attributed"]) for ev in row["evidence"]]
        extracted.append((item, evidence, row))
        for ev in evidence:
            groups[ev.key].append(ev)

    rows = {}
    confirmed_alerts, denied_fires, airspace_facts = [], [], []
    for key, values in sorted(groups.items()):
        kind, code = key
        status, winner, reason, reason_en = result(values)
        direct = any(x.article.role == "official" and x.stance == winner for x in values)
        if kind == "alert" and status == "confirmed" and winner == "support":
            confirmed_alerts.append(code)
        if kind == "fire" and status == "confirmed" and winner == "deny" and direct:
            denied_fires.append(code)
        if key in AIR_CLAIMS:
            name, text, text_en = AIR_CLAIMS[key]
            if ":".join(key) in superseded:
                status, winner, direct = "unverified", None, False
                reason = "Relatare inițială; consultați bilanțul oficial ulterior din rezumat."
                reason_en = "Early report; see the later official update in the summary."
            if status == "confirmed":
                prefix = "Sursele susțin" if winner == "support" else "Sursele contrazic"
                prefix_en = "Sources support" if winner == "support" else "Sources contradict"
                airspace_facts.append({
                    "text": f"{prefix} afirmația: «{text}».",
                    "text_en": f'{prefix_en} the claim: “{text_en}.”',
                    "claim_ids": [":".join(key)],
                })
        else:
            name = NAMES[code]
            if kind == "alert":
                text = f"Mesaj RO-ALERT transmis în zone din {name}"
                text_en = f"RO-ALERT message issued in parts of {name}"
            else:
                text = f"Afirmația că o dronă a provocat un incendiu în {name}"
                text_en = f"Claim that a drone caused a fire in {name}"
        rows[key] = {
            "id": ":".join(key), "kind": kind, "county": code if code in COUNTIES else None, "name": name,
            "text": text, "text_en": text_en,
            "status": "contradicted" if winner == "deny" and direct else status,
            "winner": winner, "direct": direct, "reason": reason, "reason_en": reason_en,
            "evidence": [citation(ev) for ev in sorted(values, key=lambda ev: ev.article.role != "official")],
        }

    articles = []
    for item, evidence, record in sorted(
        extracted, key=lambda entry: entry[0].published or entry[0].observed, reverse=True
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
        articles.append({
            **{key: value for key, value in record.items() if key != "evidence"},
            "status": strongest, "checks": checks,
        })
    return {
        "day": str(day) if day else None, "narrative": summarize(day, confirmed_alerts, denied_fires) + airspace_facts,
        "articles": articles, "claims": list(rows.values()),
        "alert_counties": [row for row in rows.values() if row["kind"] == "alert" and row["winner"] != "deny"],
    }
