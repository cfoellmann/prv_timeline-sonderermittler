/* Reine Timeline-Logik – ohne DOM.
 * Im Browser über window.TimelineLogic verfügbar, in Node per require().
 */
(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.TimelineLogic = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // Datumswerte sind Kalendertage, keine Zeitpunkte: date-only Strings werden
  // lokal geparst, damit Anzeige und Jahresgruppierung nicht durch UTC verrutschen.
  function parseDate(value) {
    if (!value) return null;
    const s = String(value);
    if (/^\d{4}$/.test(s)) return new Date(Number(s), 0, 1);
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) {
      const [y, m, d] = s.split('-').map(Number);
      return new Date(y, m - 1, d);
    }
    const date = new Date(s);
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function storySortKey(folge) {
    // Folgen ohne Story-Datum nach hinten — Sortierschlüssel = Infinity.
    if (folge.story_jahr == null) return Number.POSITIVE_INFINITY;
    const j = folge.story_jahr;
    const m = folge.story_monat ?? 6;   // unbekannter Monat → Mitte
    const t = folge.story_tag ?? 15;    // unbekannter Tag → Mitte
    // Tiebreaker: Folgennummer innerhalb gleicher Serie + Erscheinungsdatum
    return j * 1e10 + m * 1e8 + t * 1e6;
  }

  function erschienenSortKey(folge) {
    const date = parseDate(folge.erschienen);
    return date ? date.getTime() : Number.POSITIVE_INFINITY;
  }

  function compareFolgen(a, b, mode) {
    const fnA = mode === 'story' ? storySortKey(a) : erschienenSortKey(a);
    const fnB = mode === 'story' ? storySortKey(b) : erschienenSortKey(b);
    if (fnA !== fnB) return fnA - fnB;
    // Fallback: Serie-id, dann Folgen-Nummer
    if (a.serie !== b.serie) return a.serie.localeCompare(b.serie);
    return (a.nummer || 0) - (b.nummer || 0);
  }

  function formatStoryDate(folge) {
    if (folge.story_jahr == null) {
      return folge.story_anmerkung ? '— (' + folge.story_anmerkung + ')' : 'Story-Datum unbekannt';
    }
    const j = folge.story_jahr;
    const m = folge.story_monat;
    const t = folge.story_tag;
    if (folge.story_praezision === 'tag' && t && m) {
      return `${String(t).padStart(2, '0')}.${String(m).padStart(2, '0')}.${j}`;
    }
    if (folge.story_praezision === 'monat' && m) {
      const monate = ['Jan', 'Feb', 'März', 'Apr', 'Mai', 'Juni', 'Juli', 'Aug', 'Sept', 'Okt', 'Nov', 'Dez'];
      return `${monate[m - 1]} ${j}`;
    }
    if (folge.story_praezision === 'geschaetzt') {
      return `ca. ${j}`;   // abgeleitet, nicht belegt
    }
    return String(j);
  }

  function formatErschienen(d) {
    if (/^\d{4}$/.test(String(d || ''))) return String(d);   // nur Jahr belegt
    const date = parseDate(d);
    if (!date) return d ? String(d) : '–';
    return date.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
  }

  function passesFilter(folge, filters) {
    const {
      serienAktiv, zirkelAktiv,
      showStubs = true, showUnknown = true, sort = 'story',
    } = filters;
    if (!serienAktiv.has(folge.serie)) return false;
    const z = folge.zirkel || 'unklar';
    if (!zirkelAktiv.has(z)) return false;
    if (!showStubs && (folge.spoiler_level === 'stub' || folge.status === 'stub')) return false;
    if (sort === 'story' && !showUnknown && folge.story_jahr == null) return false;
    return true;
  }

  function matchesSearch(folge, serie, query) {
    const q = String(query || '').trim().toLowerCase();
    if (!q) return true;
    const haystack = [
      folge.titel, folge.story_anmerkung, folge.logline,
      serie ? serie.titel : '', serie ? serie.kurz : '',
      String(folge.nummer ?? ''),
    ].join(' ').toLowerCase();
    return q.split(/\s+/).every(part => haystack.includes(part));
  }

  function groupBy(arr, keyFn) {
    const map = new Map();
    for (const item of arr) {
      const k = keyFn(item);
      if (!map.has(k)) map.set(k, []);
      map.get(k).push(item);
    }
    return map;
  }

  return {
    parseDate, storySortKey, erschienenSortKey, compareFolgen,
    formatStoryDate, formatErschienen, passesFilter, matchesSearch, groupBy,
  };
});
