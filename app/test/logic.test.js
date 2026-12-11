'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');

const {
  parseDate, storySortKey, erschienenSortKey, compareFolgen,
  formatStoryDate, formatErschienen, passesFilter, matchesSearch, groupBy,
} = require('../logic.js');

test('parseDate: Kalendertage werden lokal geparst', () => {
  const d = parseDate('2026-12-25');
  assert.equal(d.getFullYear(), 2026);
  assert.equal(d.getMonth(), 11);
  assert.equal(d.getDate(), 25);
  const y = parseDate('1895');
  assert.equal(y.getFullYear(), 1895);
  assert.equal(y.getMonth(), 0);
  assert.equal(y.getDate(), 1);
  assert.equal(parseDate(null), null);
  assert.equal(parseDate('kein Datum'), null);
});

test('storySortKey: undatierte Folgen landen hinten', () => {
  assert.equal(storySortKey({ story_jahr: null }), Infinity);
  assert.ok(storySortKey({ story_jahr: 1895 }) < storySortKey({ story_jahr: 1896 }));
  assert.ok(storySortKey({ story_jahr: 1895, story_monat: 1 })
    < storySortKey({ story_jahr: 1895, story_monat: 2 }));
  assert.ok(storySortKey({ story_jahr: 1895, story_monat: 6, story_tag: 1 })
    < storySortKey({ story_jahr: 1895, story_monat: 6, story_tag: 15 }));
});

test('storySortKey: fehlender Monat/Tag wird auf die Mitte gelegt', () => {
  assert.equal(
    storySortKey({ story_jahr: 1895 }),
    storySortKey({ story_jahr: 1895, story_monat: 6, story_tag: 15 }),
  );
});

test('erschienenSortKey: Datum ordernt, Unbekanntes hinten', () => {
  assert.equal(erschienenSortKey({ erschienen: null }), Infinity);
  assert.ok(erschienenSortKey({ erschienen: '2020-01-01' })
    < erschienenSortKey({ erschienen: '2021-01-01' }));
  assert.ok(erschienenSortKey({ erschienen: '1895' })
    < erschienenSortKey({ erschienen: '1896' }));
});

test('compareFolgen: Story-Modus, Erscheinungs-Modus und Tiebreaker', () => {
  const a = { serie: 'a', nummer: 2, story_jahr: 1895, erschienen: '2020-01-01' };
  const b = { serie: 'b', nummer: 1, story_jahr: 1895, erschienen: '2019-01-01' };
  const undatiert = { serie: 'a', nummer: 1, story_jahr: null, erschienen: null };
  assert.ok(compareFolgen(a, undatiert, 'story') < 0);
  assert.ok(compareFolgen(a, b, 'story') < 0);          // gleicher Story-Key → Serie 'a' vor 'b'
  assert.ok(compareFolgen(a, b, 'erschienen') > 0);     // 2020 nach 2019
  assert.ok(compareFolgen(undatiert, a, 'erschienen') > 0);
  assert.ok(compareFolgen(
    { serie: 'a', nummer: 1, story_jahr: 1895 },
    { serie: 'a', nummer: 2, story_jahr: 1895 },
    'story',
  ) < 0);
});

test('formatStoryDate: alle Präzisionsstufen', () => {
  assert.equal(formatStoryDate({
    story_jahr: 1895, story_monat: 4, story_tag: 5, story_praezision: 'tag',
  }), '05.04.1895');
  assert.equal(formatStoryDate({
    story_jahr: 1895, story_monat: 4, story_praezision: 'monat',
  }), 'Apr 1895');
  assert.equal(formatStoryDate({ story_jahr: 1895, story_praezision: 'geschaetzt' }), 'ca. 1895');
  assert.equal(formatStoryDate({ story_jahr: 1895, story_praezision: 'jahr' }), '1895');
  assert.equal(formatStoryDate({
    story_jahr: null, story_anmerkung: 'Frühjahr 1895',
  }), '— (Frühjahr 1895)');
  assert.equal(formatStoryDate({ story_jahr: null }), 'Story-Datum unbekannt');
});

test('formatErschienen: Datum, Jahr und leere Werte', () => {
  assert.equal(formatErschienen(null), '–');
  assert.equal(formatErschienen('2026-12-25'), '25.12.2026');
  assert.equal(formatErschienen('1895'), '1895');
});

test('passesFilter: Serie, Zirkel, Stubs und unbekanntes Story-Datum', () => {
  const base = {
    serienAktiv: new Set(['a']),
    zirkelAktiv: new Set(['direkt']),
    showStubs: true,
    showUnknown: true,
    sort: 'story',
  };
  const folge = { serie: 'a', zirkel: 'direkt', spoiler_level: 'grob' };
  assert.equal(passesFilter(folge, base), true);
  assert.equal(passesFilter({ ...folge, serie: 'b' }, base), false);
  assert.equal(passesFilter({ ...folge, zirkel: 'kein' }, base), false);
  assert.equal(passesFilter({ serie: 'a' }, base), false);   // Default-Zirkel ist unklar
  assert.equal(passesFilter({ serie: 'a' }, { ...base, zirkelAktiv: new Set(['unklar']) }), true);
  assert.equal(passesFilter({ ...folge, spoiler_level: 'stub' }, { ...base, showStubs: false }), false);
  const ohneDatum = { ...folge, story_jahr: null };
  assert.equal(passesFilter(ohneDatum, { ...base, showUnknown: false }), false);
  assert.equal(passesFilter(ohneDatum, { ...base, showUnknown: false, sort: 'erschienen' }), true);
});

test('matchesSearch: Titel, Serie, Nummer, mehrere Begriffe', () => {
  const folge = {
    titel: 'Der Fluch der Harringtons', nummer: 61,
    story_anmerkung: 'Windsor', logline: null,
  };
  const serie = { titel: 'Oscar Wilde & Mycroft Holmes', kurz: 'OWMH' };
  assert.equal(matchesSearch(folge, serie, ''), true);
  assert.equal(matchesSearch(folge, serie, '   '), true);
  assert.equal(matchesSearch(folge, serie, 'harrington'), true);
  assert.equal(matchesSearch(folge, serie, 'HARRINGTON'), true);
  assert.equal(matchesSearch(folge, serie, 'owmh 61'), true);
  assert.equal(matchesSearch(folge, serie, 'fluch windsor'), true);
  assert.equal(matchesSearch(folge, serie, 'dracula'), false);
});

test('groupBy: gruppiert in Einfügereihenfolge', () => {
  const map = groupBy([1, 2, 3, 4], n => (n % 2 ? 'ungerade' : 'gerade'));
  assert.deepEqual([...map.keys()], ['ungerade', 'gerade']);
  assert.deepEqual(map.get('ungerade'), [1, 3]);
  assert.deepEqual(map.get('gerade'), [2, 4]);
});
