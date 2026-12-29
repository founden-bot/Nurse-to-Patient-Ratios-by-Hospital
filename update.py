#!/usr/bin/env python3
"""Rebuilds the public list of nurse-to-patient ratios by hospital from the file NursingJobs.Now publishes: README.md, one page
per hospital employer and per state with several, and the same rows as data. Standard library only.

    LIST=ratios python3 update.py

Which postings state a ratio, the words around it and the figures by unit, hospital and state come from that file
(https://nursingjobs.now/nurse-to-patient-ratios.json). This script only lays them out, and writes nothing when it looks broken.
"""
import csv
import io
import json
import os
import re
import sys
import urllib.request

SOURCE = os.environ.get("SOURCE", "https://nursingjobs.now/nurse-to-patient-ratios.json")
SITE = "https://nursingjobs.now"
OWNER = "founden-bot"
ROOT = os.environ.get("ROOT", os.path.dirname(os.path.abspath(__file__)))
LISTS = {"ratios": {"repo": "Nurse-to-Patient-Ratios-by-Hospital", "title": "Nurse-to-Patient Ratios by Hospital", "tag": "utm_source=github&utm_medium=nurse-ratio-list"}}
FEWEST = 200      # fewer jobs than this is a broken file, not a list
OWN_PAGE = 3      # an employer or a state has its own page from this many jobs
UNITS = [
    ("icu", "Intensive care (ICU)", "ICU"),
    ("step-down", "Step-down and progressive care", "Step-down"),
    ("telemetry", "Telemetry", "Telemetry"),
    ("med-surg", "Medical-surgical", "Med-surg"),
    ("emergency", "Emergency", "ER"),
    ("labor-and-delivery", "Labor and delivery, postpartum", "L&D, postpartum"),
    ("nicu", "Newborn intensive care (NICU)", "NICU"),
    ("pediatrics", "Pediatrics", "Pediatrics"),
    ("operating-room", "Operating room and perioperative", "OR, PACU"),
    ("cardiac", "Cardiac", "Cardiac"),
    ("neuro", "Neurology", "Neuro"),
    ("oncology", "Oncology", "Oncology"),
    ("behavioral-health", "Behavioral health", "Behavioral"),
    ("rehabilitation", "Rehabilitation", "Rehab"),
]
SHORT = {u: s for u, _, s in UNITS}
MATRIX = ["icu", "step-down", "telemetry", "med-surg", "emergency"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
STATES = dict(p.split(":") for p in ("AL:Alabama,AK:Alaska,AZ:Arizona,AR:Arkansas,CA:California,CO:Colorado,CT:Connecticut,DE:Delaware,DC:District of Columbia,FL:Florida,GA:Georgia,HI:Hawaii,ID:Idaho,IL:Illinois,IN:Indiana,IA:Iowa,KS:Kansas,KY:Kentucky,LA:Louisiana,ME:Maine,MD:Maryland,MA:Massachusetts,MI:Michigan,MN:Minnesota,MS:Mississippi,MO:Missouri,MT:Montana,NE:Nebraska,NV:Nevada,NH:New Hampshire,NJ:New Jersey,NM:New Mexico,NY:New York,NC:North Carolina,ND:North Dakota,OH:Ohio,OK:Oklahoma,OR:Oregon,PA:Pennsylvania,RI:Rhode Island,SC:South Carolina,SD:South Dakota,TN:Tennessee,TX:Texas,UT:Utah,VT:Vermont,VA:Virginia,WA:Washington,WV:West Virginia,WI:Wisconsin,WY:Wyoming").split(","))

CODES = {name: code for code, name in STATES.items()}


def text(value):
    return re.sub(r"\s+", " ", str(value or "")).replace("|", ", ").replace("[", "(").replace("]", ")").replace("<", "").replace(">", "").strip()


def day(iso, year=True):
    return f"{MONTHS[int(iso[5:7]) - 1]} {int(iso[8:10])}" + (f", {iso[:4]}" if year else "")


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def ratio(low, high):
    return f"1:{low}" if low == high else f"1:{low} to 1:{high}"


def words(job):
    """The posting's words right around its ratio: a day and a night ratio, or a second unit's, stand there."""
    q = text(job["quote"]).strip(". ")
    m = re.search(r"\b[1-9]\s*(?::|to)\s*[1-9]\b", q)
    if not m or len(q) <= 150:
        return q
    start = q.rfind(" ", 0, max(0, m.start() - 55)) + 1
    end = q.find(" ", min(len(q), m.end() + 75))
    return ("... " if start else "") + q[start:end if end > 0 else len(q)].strip(" ,;") + (" ..." if end > 0 else "")


def main():
    me = LISTS["ratios"]
    link = lambda url: f"{url}{'&' if '?' in url else '?'}{me['tag']}"
    if SOURCE.startswith("http"):
        req = urllib.request.Request(SOURCE, headers={"User-Agent": "nursingjobsnow-public-list/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            doc = json.load(r)
    else:
        with open(SOURCE) as f:
            doc = json.load(f)
    jobs = doc["jobs"]
    if len(jobs) < FEWEST:
        sys.exit(f"{len(jobs)} jobs read: keeping the last list")
    read = day(doc["read"])
    own = [j for j in jobs if not j["agency"]]
    travel = [j for j in jobs if j["agency"]]
    stated = {h["employer_slug"]: h for h in doc["by_hospital"]}
    hospitals, states = {}, {}
    for j in own:
        hospitals.setdefault((j["employer"], j["employer_slug"]), []).append(j)
    for j in jobs:
        for code in j["states"]:
            if code in STATES:
                states.setdefault(STATES[code], []).append(j)

    ranked = lambda d: sorted(d.items(), key=lambda x: (-len(x[1]), str(x[0])))
    units_of = lambda j: ", ".join(SHORT[u] for u, _, _ in UNITS if u in j["units"])

    def rows(some):
        out = ["| Ratio | Job | Employer | Where | Posted on |", "|---|---|---|---|---|"]
        for j in some:
            out.append(f"| **{ratio(j['patients_low'], j['patients_high'])}** | [{text(j['title'])}]({link(j['url'])}) | {text(j['employer'])} | {text(j['place'])} | {day(j['posted'], False)} |")
        return out

    def quoted(some):
        return [f"- **{ratio(j['patients_low'], j['patients_high'])}** [{text(j['title'])}]({link(j['url'])}), {text(j['place'])}, posted {day(j['posted'], False)}: \"{words(j)}\"" for j in some]

    def by_unit(units, fewest=OWN_PAGE):
        """A table of units as the file states them (the site's lib/ratio-list.ts ratioUnits)."""
        of = {u["unit"]: u for u in units if u["jobs"] >= fewest}
        lines = [f"| {name} | **{ratio(*of[unit]['stated'])}** | {ratio(*of[unit]['most'])} | {of[unit]['jobs']} |" for unit, name, _ in UNITS if unit in of]
        return ["| Unit | Stated most often | Nine in ten postings within | Postings |", "|---|---|---|---:|", *lines] if lines else []

    written = {}

    def page(path, title, description, lines):
        # GitHub Pages makes the README the home page only when it carries no front matter.
        head = [] if path == "README.md" else ["---", f"title: {json.dumps(title)}", f"description: {json.dumps(description)}", "---", ""]
        written[path] = "\n".join([*head, f"# {title}", "", *lines, ""])

    caution = "A ratio here is what the posting says for that unit on the day it was posted, not a promise and not the hospital's average. A posting that gives one for days and another for nights is listed with its first, so open it. In the interview, ask what the ratio was on the last three shifts."
    for (name, key), some in ranked(hospitals):
        if len(some) >= OWN_PAGE:
            where = ", ".join(sorted({STATES[c] for j in some for c in j["states"] if c in STATES}))
            table = by_unit(stated[key]["units"])
            low, high = min(j["patients_low"] for j in some), max(j["patients_high"] for j in some)
            page(f"hospitals/{key}.md", f"{name} Nurse-to-Patient Ratios", f"The nurse-to-patient ratios {name} states in {len(some)} open nursing jobs, by unit. Updated every day.",
                 [f"**{text(name)} states {ratio(low, high)} across {len(some)} open nursing jobs{' in ' + where if where else ''}. Updated {read}.**", "", f"> {caution}", "",
                  *(["## By unit", "", *table, ""] if table else []), "## The jobs, in the postings' own words", "", *quoted(some), "", "[All hospitals](../README.md)"])
    for name, some in ranked(states):
        if len(some) >= OWN_PAGE:
            table = by_unit(doc["by_state"].get(CODES[name], []))
            mine, away = [j for j in some if not j["agency"]], [j for j in some if j["agency"]]
            page(f"states/{slug(name)}.md", f"Nurse-to-Patient Ratios in {name}", f"What {len(some)} open nursing jobs in {name} say about how many patients one nurse gets, by unit and by hospital. Updated every day.",
                 [f"**{len(some)} open nursing jobs in {name} state a ratio, {len(mine)} of them posted by the hospital or its health system. Updated {read}.**", "", f"> {caution}", "",
                  *(["## By unit", "", *table, ""] if table else []),
                  *(["## Posted by hospitals", "", *rows(mine), ""] if mine else []),
                  *(["## Travel and contract assignments", "", "Posted by staffing agencies, for a hospital their posting may not name.", "", *rows(away), ""] if away else []),
                  "[All states](../README.md#by-state)"])

    has = lambda kind, name: f"{kind}/{name}.md" in written
    matrix = [f"| Hospital or health system | {' | '.join(SHORT[u] for u in MATRIX)} | Other or several units | Jobs |", f"|---|{'---|' * (len(MATRIX) + 1)}---:|"]
    for (name, key), some in ranked(hospitals):
        mine = stated[key]
        of = {u["unit"]: ratio(*u["all"]) for u in mine["units"]}
        cell = f"[{text(name)}](hospitals/{key}.md)" if has("hospitals", key) else f"[{text(name)}]({link(some[0]['url'])})"
        matrix.append(f"| {cell} | {' | '.join(of.get(u, '') for u in MATRIX)} | {ratio(*mine['other']) if mine['other'] else ''} | {len(some)} |")
    page("README.md", me["title"], "",
         ["How many patients one nurse gets, by hospital and by unit, as US hospitals and staffing agencies state it in their own open job postings.", "",
          f"**{len(own)} open jobs at {len(hospitals)} hospitals and health systems, and {len(travel):,} travel and contract assignments, state a ratio. Updated {read}.**", "",
          f"[NursingJobs.Now]({link(doc['source']['url'])}) reads the postings every night, and this list follows. Every ratio opens the posting it comes from.", "",
          f"> {caution}", "",
          "## By hospital and unit", "", "The fewest and the most patients per nurse the employer's open postings state. An empty cell means no open posting says.", "", *matrix, "",
          "## By unit, across the country", "", "Every posting that names the unit in its title, hospitals and agencies together. A job for an ICU and a ward at once is left out, since its ratio is one of the two.", "", *by_unit(doc["by_unit"]), "",
          "## By state", "",
          ", ".join(f"[{n}](states/{slug(n)}.md) ({len(s)})" if has("states", slug(n)) else f"{n} ({len(s)})" for n, s in ranked(states)), "",
          "## More for nurses choosing a job", "",
          f"- [Travel nurse pay by state and specialty](https://github.com/{OWNER}/Travel-Nurse-Pay-by-State-2027), read every day",
          f"- [What a sign-on bonus costs you if you leave](https://github.com/{OWNER}/us-nursing-sign-on-bonuses-2027), hospital by hospital",
          f"- [New grad nurse jobs and residencies, 2027](https://github.com/{OWNER}/2027-New-Grad-Nurse-Jobs)",
          f"- [Registered nurse jobs by state and specialty, 2027](https://github.com/{OWNER}/Registered-Nurse-Jobs-2027)", "",
          "## The data", "",
          f"[data/ratios.csv](data/ratios.csv) and [data/ratios.json](data/ratios.json) hold every row with the posting's own words around the ratio, free to reuse with credit (CC BY 4.0): \"Ratios from NursingJobs.Now\"."])

    table = io.StringIO()
    out = csv.writer(table, lineterminator="\n")
    out.writerow(["employer", "staffing_agency", "job", "units", "patients_per_nurse_low", "patients_per_nurse_high", "words_in_the_posting", "place", "states", "posted", "url"])
    for j in jobs:
        out.writerow([j["employer"], "yes" if j["agency"] else "no", j["title"], units_of(j), j["patients_low"], j["patients_high"], re.sub(r"\s+", " ", j["quote"]).strip(), j["place"], " ".join(j["states"]), j["posted"], j["url"]])
    written["data/ratios.csv"] = table.getvalue()
    written["data/ratios.json"] = json.dumps({"source": doc["source"], "read": doc["read"], "note": doc["note"], "jobs": jobs}, indent=1, ensure_ascii=False) + "\n"
    base = f"https://{OWNER}.github.io/{me['repo']}/"
    written["data/pages.txt"] = "\n".join([base] + sorted(base + p[:-3] + ".html" for p in written if p.startswith(("states/", "hospitals/")))) + "\n"
    for folder in ("states", "hospitals"):
        old = os.path.join(ROOT, folder)
        for name in os.listdir(old) if os.path.isdir(old) else []:
            if f"{folder}/{name}" not in written:
                os.remove(os.path.join(old, name))
    for path, body in written.items():
        full = os.path.join(ROOT, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(body)
    print(f"{len(jobs)} jobs, {len(own)} at {len(hospitals)} hospital employers, {sum(p.startswith('states/') for p in written)} state pages, {sum(p.startswith('hospitals/') for p in written)} hospital pages")


if __name__ == "__main__":
    main()
