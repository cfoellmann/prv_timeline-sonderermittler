#!/usr/bin/env python3
"""Konsistenzprüfung für Vault und Timeline-App-Daten.

Prüft ohne externe Abhängigkeiten:
  - Dateiformat: kein BOM, keine CRLF-Zeilenenden in Markdown
  - Frontmatter: Pflichtfelder je Seitentyp, erlaubte Werte
  - Wiki-Slugs und eindeutige Wikilink-Ziele
  - Wikilinks: alle Ziele auflösbar (historische Lint-Berichte ausgenommen)
  - index.md: verlinkt jede Wiki-Seite
  - app/data/folgen.json: Pflichtfelder, eindeutige IDs, gültige Verweise
  - Abgleich Wiki ↔ folgen.json: die sechs Pflichtfelder je Folge
  - Serienzählung: folgen_count + watchlist_count gegen folgen[]

Aufruf:  python tools/validate.py
Exit-Code 0 = alles grün, 1 = mindestens ein Fehler.
"""
import json
import os
import re
import sys
import urllib.parse
from collections import Counter, defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAULT = os.path.join(REPO, 'vault', 'Sonderermittler der Krone')
WIKI = os.path.join(VAULT, 'wiki')
DATA = os.path.join(REPO, 'app', 'data', 'folgen.json')
INDEX = os.path.join(VAULT, 'index.md')

TYPES = {'folge', 'serie', 'figur', 'konzept', 'uebersicht', 'weiterleitung', 'query'}
STATUS = {'stub', 'entwurf', 'recherchiert', 'review', 'final', 'weiterleitung'}
ZIRKEL_FOLGE = {'direkt', 'indirekt', 'kein', 'unklar'}
ZIRKEL_GROB = {'true', 'false', 'unklar'}
SPOILER = {'grob', 'voll', 'stub'}
FRAKTION = {'held', 'antagonist', 'ambivalent', 'zirkel-umfeld'}
PRAEZISION = {'tag', 'monat', 'jahr', 'geschaetzt', 'unbekannt'}

COMMON_REQUIRED = ('type', 'titel', 'status', 'tags', 'quellen')
TYPE_REQUIRED = {
    'folge': ('serie', 'nummer', 'erschienen', 'zirkel', 'spoiler_level'),
    'serie': ('zirkel', 'folgen_count'),
    'weiterleitung': ('ziel',),
}
FOLGE_WIKI_FIELDS = ('titel', 'erschienen', 'nummer', 'serie', 'zirkel', 'spoiler_level')
JSON_FOLGE_REQUIRED = ('id', 'serie', 'nummer', 'titel', 'erschienen',
                       'story_praezision', 'zirkel', 'spoiler_level', 'wiki')
JSON_SERIE_REQUIRED = ('id', 'titel', 'kurz', 'verlag', 'genre', 'farbe', 'wiki')

# Historische Lint-Berichte sind Momentaufnahmen und dürfen damals defekte Links zitieren.
HISTORICAL = re.compile(r'^wiki/queries/lint-')

errors = []


def err(category, message):
    errors.append((category, message))


def parse_frontmatter(text):
    """Minimaler YAML-Leser: Top-Level-Skalare und Listen reichen für dieses Schema."""
    if not text.startswith('---\n'):
        return None
    end = text.find('\n---\n', 4)
    if end == -1:
        return None
    data, list_key = {}, None
    for line in text[4:end].splitlines():
        if not line.strip():
            continue
        m = re.match(r'^([A-Za-z_][\w-]*):\s*(.*)$', line)
        if m:
            key, value = m.group(1), m.group(2).strip()
            if value == '':
                data[key] = []
                list_key = key
            elif value.startswith('[') and value.endswith(']'):
                data[key] = [item.strip() for item in value[1:-1].split(',') if item.strip()]
                list_key = None
            else:
                data[key] = value.strip('"').strip("'")
                list_key = None
        elif line.lstrip().startswith('- ') and list_key:
            data[list_key].append(line.lstrip()[2:].strip())
    return data


def read_markdown(path):
    raw = open(path, 'rb').read()
    if raw.startswith(b'\xef\xbb\xbf'):
        err('Format', f'{rel(path)}: UTF-8-BOM')
    if b'\r\n' in raw:
        err('Format', f'{rel(path)}: CRLF-Zeilenenden')
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        err('Format', f'{rel(path)}: kein gültiges UTF-8 ({exc})')
        return ''


def rel(path, base=None):
    return os.path.relpath(path, base or REPO)


def collect_pages():
    pages = {}
    for root, dirs, files in os.walk(VAULT):
        dirs[:] = [d for d in dirs if d != '.obsidian']
        for name in files:
            if name.endswith('.md'):
                path = os.path.join(root, name)
                pages[rel(path, VAULT)[:-3]] = path
    return pages


def strip_code(text):
    text = re.sub(r'````.*?````', '', text, flags=re.S)
    text = re.sub(r'```.*?```', '', text, flags=re.S)
    text = re.sub(r'`[^`\n]*`', '', text)
    return text


LINK_RE = re.compile(r'(!?)\[\[([^\]]+?)\]\]')


def headings(text):
    found = set()
    for line in text.splitlines():
        m = re.match(r'^#{1,6}\s+(.*?)\s*$', line)
        if m:
            found.add(re.sub(r'[*_`\[\]]', '', m.group(1)).strip())
    return found


def resolve_link(target, pages, by_basename):
    t = target.split('|')[0].split('#')[0].strip().rstrip('\\').strip()
    if not t:
        return []
    if t.endswith('.md'):
        t = t[:-3]
    if t in pages:
        return [t]
    if t in by_basename:
        return by_basename[t]
    return [r for r in pages if r.endswith('/' + t)]


def check_wiki_pages(pages, by_basename):
    for page_rel, path in sorted(pages.items()):
        if not page_rel.startswith('wiki/'):
            continue
        name = os.path.basename(page_rel)
        if not re.match(r'^[a-z0-9]+(?:-[a-z0-9]+)*$', name):
            err('Slug', f'{page_rel}: Dateiname verletzt die Slug-Konvention')

        text = read_markdown(path)
        meta = parse_frontmatter(text)
        if meta is None:
            err('Frontmatter', f'{page_rel}: kein YAML-Frontmatter')
            continue

        typ = meta.get('type')
        if typ not in TYPES:
            err('Frontmatter', f'{page_rel}: ungültiger type {typ!r}')
            continue
        for key in COMMON_REQUIRED + TYPE_REQUIRED.get(typ, ()):
            if key not in meta:
                err('Frontmatter', f'{page_rel}: Pflichtfeld fehlt: {key}')

        status = meta.get('status')
        if status is not None and status not in STATUS:
            err('Frontmatter', f'{page_rel}: ungültiger status {status!r}')
        zirkel = meta.get('zirkel')
        if zirkel is not None:
            allowed = ZIRKEL_FOLGE if typ == 'folge' else ZIRKEL_GROB
            if zirkel not in allowed:
                err('Frontmatter', f'{page_rel}: ungültiger zirkel-Wert {zirkel!r}')
        spoiler = meta.get('spoiler_level')
        if spoiler is not None and spoiler not in SPOILER:
            err('Frontmatter', f'{page_rel}: ungültiger spoiler_level {spoiler!r}')
        fraktion = meta.get('fraktion')
        if fraktion is not None and fraktion not in FRAKTION:
            err('Frontmatter', f'{page_rel}: ungültiger fraktion-Wert {fraktion!r}')
        if typ == 'folge':
            nummer = meta.get('nummer')
            if nummer is not None and not str(nummer).isdigit():
                err('Frontmatter', f'{page_rel}: nummer ist keine Zahl: {nummer!r}')
            if not re.match(r'^\d{4}(-\d{2}-\d{2})?$', str(meta.get('erschienen', ''))):
                err('Frontmatter', f'{page_rel}: erschienen hat kein gültiges Datumsformat: {meta.get("erschienen")!r}')
        if typ == 'weiterleitung':
            ziel = meta.get('ziel')
            if ziel and not resolve_link(str(ziel), pages, by_basename):
                err('Frontmatter', f'{page_rel}: Weiterleitungsziel nicht gefunden: {ziel}')
        quellen = meta.get('quellen', [])
        if isinstance(quellen, str):
            quellen = [quellen]
        for source in quellen:
            source = str(source).strip()
            if not source or source.startswith(('http://', 'https://')) or ' ' in source:
                continue
            if not (os.path.exists(os.path.join(VAULT, source))
                    or os.path.exists(os.path.join(REPO, source))):
                err('Quellen', f'{page_rel}: Quelle nicht gefunden: {source}')

        if HISTORICAL.match(page_rel):
            continue
        page_headings = headings(text)
        for bang, target in LINK_RE.findall(strip_code(text)):
            bare = target.split('|')[0].strip().rstrip('\\').strip()
            if bang and re.search(r'\.[A-Za-z0-9]+$', bare):
                if not os.path.exists(os.path.join(VAULT, bare)):
                    err('Link', f'{page_rel}: eingebettete Datei fehlt: ![[{target}]]')
                continue
            if bare.startswith('#'):
                anchor = bare[1:].strip()
                if anchor and anchor not in page_headings:
                    err('Link', f'{page_rel}: Anker nicht gefunden: [[{target}]]')
                continue
            hits = resolve_link(target, pages, by_basename)
            if not hits:
                err('Link', f'{page_rel}: Ziel nicht gefunden: [[{target}]]')
            elif len(hits) > 1:
                err('Link', f'{page_rel}: mehrdeutiges Ziel [[{target}]] → {", ".join(sorted(hits))}')


def check_index(pages, by_basename):
    text = strip_code(open(INDEX, encoding='utf-8-sig').read())
    linked = set()
    for _, target in LINK_RE.findall(text):
        hits = resolve_link(target, pages, by_basename)
        if not hits:
            err('Index', f'index.md: Linkziel nicht gefunden: [[{target}]]')
        linked.update(hits)
    wiki_pages = {p for p in pages if p.startswith('wiki/')}
    for missing in sorted(wiki_pages - linked):
        err('Index', f'index.md: Seite nicht verlinkt: {missing}')


def load_json():
    try:
        return json.load(open(DATA, encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        err('JSON', f'folgen.json nicht lesbar: {exc}')
        return None


def check_json(data, pages):
    if not re.match(r'^\d+\.\d+\.\d+$', str(data.get('schema_version', ''))):
        err('JSON', f'schema_version ungültig: {data.get("schema_version")!r}')
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', str(data.get('stand', ''))):
        err('JSON', f'stand kein Datum: {data.get("stand")!r}')

    serien = data.get('serien', [])
    folgen = data.get('folgen', [])
    for name, items in (('serien', serien), ('folgen', folgen)):
        ids = [item.get('id') for item in items]
        for dup, count in Counter(ids).items():
            if count > 1:
                err('JSON', f'{name}: doppelte id {dup!r} ({count}×)')

    serie_ids = set()
    for s in serien:
        for key in JSON_SERIE_REQUIRED:
            if key not in s:
                err('JSON', f'serie {s.get("id")!r}: Pflichtfeld fehlt: {key}')
        serie_ids.add(s.get('id'))
        wiki_path = urllib.parse.unquote(s.get('wiki') or '')
        if wiki_path and not os.path.exists(os.path.join(REPO, wiki_path)):
            err('JSON', f'serie {s.get("id")!r}: wiki-Pfad fehlt: {wiki_path}')
        elif wiki_path:
            base = os.path.basename(wiki_path)
            if base != str(s.get('id')) + '.md':
                err('JSON', f'serie {s.get("id")!r}: wiki-Dateiname passt nicht zur id: {base}')

    folge_ids = set()
    for f in folgen:
        fid = f.get('id')
        folge_ids.add(fid)
        for key in JSON_FOLGE_REQUIRED:
            if key not in f:
                err('JSON', f'folge {fid!r}: Pflichtfeld fehlt: {key}')
        if f.get('serie') not in serie_ids:
            err('JSON', f'folge {fid!r}: unbekannte serie {f.get("serie")!r}')
        if f.get('zirkel') not in ZIRKEL_FOLGE:
            err('JSON', f'folge {fid!r}: ungültiger zirkel-Wert {f.get("zirkel")!r}')
        if f.get('spoiler_level') not in SPOILER:
            err('JSON', f'folge {fid!r}: ungültiger spoiler_level {f.get("spoiler_level")!r}')
        praezision = f.get('story_praezision')
        if praezision not in PRAEZISION:
            err('JSON', f'folge {fid!r}: ungültige story_praezision {praezision!r}')
        jahr, monat, tag = f.get('story_jahr'), f.get('story_monat'), f.get('story_tag')
        if monat is not None and not 1 <= monat <= 12:
            err('JSON', f'folge {fid!r}: story_monat außerhalb 1–12')
        if tag is not None and not 1 <= tag <= 31:
            err('JSON', f'folge {fid!r}: story_tag außerhalb 1–31')
        if praezision == 'unbekannt' and jahr is not None:
            err('JSON', f'folge {fid!r}: story_praezision unbekannt, aber story_jahr gesetzt')
        if praezision in {'jahr', 'geschaetzt'} and jahr is None:
            err('JSON', f'folge {fid!r}: story_praezision {praezision}, aber story_jahr fehlt')
        if praezision == 'monat' and (jahr is None or monat is None):
            err('JSON', f'folge {fid!r}: story_praezision monat ohne Jahr/Monat')
        if praezision == 'tag' and (jahr is None or monat is None or tag is None):
            err('JSON', f'folge {fid!r}: story_praezision tag ohne Jahr/Monat/Tag')
        erschienen = f.get('erschienen')
        if erschienen is not None and not re.match(r'^\d{4}(-\d{2}-\d{2})?$', str(erschienen)):
            err('JSON', f'folge {fid!r}: erschienen ungültig: {erschienen!r}')
        wiki_path = urllib.parse.unquote(f.get('wiki') or '')
        if wiki_path:
            if not os.path.exists(os.path.join(REPO, wiki_path)):
                err('JSON', f'folge {fid!r}: wiki-Pfad fehlt: {wiki_path}')
            elif os.path.basename(wiki_path) != str(fid) + '.md':
                err('JSON', f'folge {fid!r}: wiki-Dateiname passt nicht zur id: {os.path.basename(wiki_path)}')
    return serien, folgen


def check_cross(serien, folgen, pages):
    counts = Counter(f.get('serie') for f in folgen)
    serie_texts = {}
    for s in serien:
        wiki_path = urllib.parse.unquote(s.get('wiki') or '')
        page_rel = os.path.relpath(os.path.join(REPO, wiki_path), VAULT)[:-3] if wiki_path else None
        if not page_rel or page_rel not in pages:
            continue
        text = open(pages[page_rel], encoding='utf-8-sig').read()
        meta = parse_frontmatter(text)
        if meta is None or meta.get('type') != 'serie':
            continue
        serie_texts[s['id']] = (page_rel, text)
        fc, wc = meta.get('folgen_count'), meta.get('watchlist_count', 0)
        try:
            expected = int(fc) + int(wc)
        except (TypeError, ValueError):
            err('Abgleich', f'{page_rel}: folgen_count/watchlist_count nicht numerisch')
            continue
        if counts[s['id']] != expected:
            err('Abgleich', f'{page_rel}: folgen_count+watchlist_count={expected}, '
                            f'folgen.json={counts[s["id"]]}')

    for f in folgen:
        entry = serie_texts.get(f.get('serie'))
        if entry and f'wiki/folgen/{f["id"]}' not in entry[1]:
            err('Abgleich', f'{entry[0]}: Folge nicht verlinkt: {f["id"]}')

    by_id = {f['id']: f for f in folgen}
    folgen_pages = {os.path.basename(p): path for p, path in pages.items()
                    if p.startswith('wiki/folgen/')}
    for pid in sorted(set(by_id) - set(folgen_pages)):
        err('Abgleich', f'folge {pid!r}: folgen.json-Eintrag ohne Wiki-Seite')
    for pid in sorted(set(folgen_pages) - set(by_id)):
        err('Abgleich', f'{pid}: Wiki-Seite ohne folgen.json-Eintrag')

    for fid, f in by_id.items():
        path = folgen_pages.get(fid)
        if not path:
            continue
        meta = parse_frontmatter(open(path, encoding='utf-8-sig').read()) or {}
        for key in FOLGE_WIKI_FIELDS:
            wiki_value, json_value = meta.get(key), f.get(key)
            if wiki_value is None:
                continue
            if str(wiki_value) != str(json_value):
                err('Abgleich', f'{fid}: {key} Wiki={wiki_value!r} JSON={json_value!r}')
        if meta.get('spielzeit_min') is not None and f.get('spielzeit_min') is not None \
                and str(meta['spielzeit_min']) != str(f['spielzeit_min']):
            err('Abgleich', f'{fid}: spielzeit_min Wiki={meta["spielzeit_min"]!r} '
                            f'JSON={f["spielzeit_min"]!r}')


def main():
    pages = collect_pages()
    by_basename = defaultdict(list)
    for page_rel in pages:
        by_basename[os.path.basename(page_rel)].append(page_rel)

    check_wiki_pages(pages, by_basename)
    check_index(pages, by_basename)
    data = load_json()
    if data is not None:
        serien, folgen = check_json(data, pages)
        check_cross(serien, folgen, pages)

    if errors:
        grouped = defaultdict(list)
        for category, message in errors:
            grouped[category].append(message)
        print(f'validate.py – {len(errors)} Fehler\n')
        for category in ('Format', 'Slug', 'Frontmatter', 'Quellen', 'Link', 'Index', 'JSON', 'Abgleich'):
            if category not in grouped:
                continue
            print(f'[{category}] {len(grouped[category])}')
            for message in grouped[category]:
                print('  ' + message)
            print()
        return 1

    wiki_count = sum(1 for p in pages if p.startswith('wiki/'))
    print(f'validate.py – OK: {wiki_count} Wiki-Seiten, '
          f'{len(data["folgen"])} Folgen, {len(data["serien"])} Serien, keine Befunde.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
