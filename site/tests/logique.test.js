import assert from 'node:assert/strict'
import test from 'node:test'
import { chiffresCles, cleNom, forme, pourcent, nomsFrequents, comparer, dateEnClair, differences, echapper, enumerer, normaliser, parParties, rechercher } from '../src/logique.js'

const med = (cis, denomination, codes = [], plus = {}) => ({
  cis,
  denomination,
  disponibilite: 'DISPONIBLE',
  source_composition: 'ansm',
  recherche: normaliser(denomination),
  presences: new Map(codes.map((code) => [code, { presence: 'directe' }])),
  ...plus,
})
const cis = (liste) => liste.map((m) => m.cis)

test('un médicament sans la catégorie évitée est « sans », les autres « avec »', () => {
  const r = comparer([med('1', 'A', ['lactose']), med('2', 'B', ['soja']), med('3', 'C')], new Set(['lactose']))
  assert.deepEqual([cis(r.sans), cis(r.avec), cis(r.inconnus)], [['2', '3'], ['1'], []])
})

test('une composition incomplète n’est jamais « sans »', () => {
  const incomplete = { source_composition: 'incomplete' }
  const r = comparer([med('1', 'A', [], incomplete), med('2', 'B', ['lactose'], incomplete)], new Set(['lactose']))
  assert.deepEqual([cis(r.sans), cis(r.avec), cis(r.inconnus)], [[], ['2'], ['1']])
})

test('traces, mélanges et signalements ANSM comptent comme présents', () => {
  for (const presence of ['trace', 'melange', 'ansm_seulement']) {
    const m = med('1', 'A', [], { presences: new Map([['soja', { presence }]]) })
    assert.equal(comparer([m], new Set(['soja'])).avec.length, 1)
  }
})

test('indisponibles masqués, médicament consulté exclu, disponibles en premier', () => {
  const membres = [
    med('1', 'A', [], { disponibilite: 'PARTIELLE' }),
    med('2', 'B'),
    med('3', 'C', [], { disponibilite: 'INDISPONIBLE' }),
    med('4', 'D'),
  ]
  assert.deepEqual(cis(comparer(membres, new Set(), { masquerIndisponibles: true, sauf: '4' }).sans), ['2', '1'])
  assert.equal(comparer(membres, new Set()).sans.length, 4)
})

test('côte à côte : en moins, en plus, communs, absents', () => {
  const categories = ['lactose', 'soja', 'saccharose', 'ble'].map((code) => ({ code }))
  const codes = (r) => Object.fromEntries(Object.entries(r).map(([cle, liste]) => [cle, liste.map((c) => c.code)]))
  const a = med('1', 'A', ['lactose', 'soja'])
  const b = med('2', 'B', ['soja', 'saccharose'])
  assert.deepEqual(codes(differences(a, b, categories)),
    { enMoins: ['lactose'], enPlus: ['saccharose'], communs: ['soja'], absents: ['ble'], incertains: [] })

  // Composition incomplète : une absence n'est jamais une différence, d'un côté comme de l'autre.
  const flou = med('3', 'C', ['soja'], { source_composition: 'incomplete' })
  for (const r of [differences(a, flou, categories), differences(flou, a, categories)]) {
    assert.deepEqual(codes(r),
      { enMoins: [], enPlus: [], communs: ['soja'], absents: [], incertains: ['lactose', 'saccharose', 'ble'] })
  }
})

test('noms identiques : casse, accents et ponctuation ignorés, pas les synonymes', () => {
  assert.equal(cleNom('Gélatine'), cleNom('gelatine '))
  assert.equal(cleNom('silice colloïdale, anhydre'), cleNom('Silice colloïdale anhydre'))
  assert.notEqual(cleNom('phosphate disodique dihydraté'), cleNom('hydrogénophosphate de sodium dihydraté'))
})

test('noms d’un excipient : écritures réunies, précision utile, lignes mal découpées écartées', () => {
  const lignes = (libelle, cis, precision = null) => cis.map((c) => ({ cis: c, libelle, precision }))
  const r = nomsFrequents([
    ...lignes('Lécithine', ['1', '2'], 'de soja'),
    ...lignes('lécithine', ['2', '3', '4'], 'soja'),
    ...lignes('− huile de soja', ['1', '2', '3'], 'raffinée'),
    ...lignes('macrogol et soja', ['1', '2', '3']),
    ...lignes('soja', ['1', '1', '1']),
  ], ['soja'])
  assert.deepEqual(r, [{ n: 4, nom: 'lécithine (soja)' }, { n: 3, nom: 'huile de soja' }])
})

test('forme lue dans le nom, sans trancher les cas ambigus', () => {
  assert.equal(forme('MOPRAL 20 mg, gélule gastro-résistante'), 'gelule')
  assert.equal(forme('X 10 mg, comprimé pour suspension buvable'), 'comprime')
  assert.equal(forme('X, solution injectable pour perfusion'), 'injectable')
  assert.equal(forme('X, comprimé et gélule'), null)
  assert.equal(forme('X, crème'), null)
})

test('chiffres clés : compositions incomplètes exclues', () => {
  const melange = { presences: new Map([['soja', { presence: 'melange' }]]) }
  const r = chiffresCles([
    med('1', 'A, comprimé', ['lactose', 'soja']),
    med('2', 'B, gélule', [], melange),
    med('3', 'C, comprimé'),
    med('4', 'D, comprimé', ['lactose'], { source_composition: 'incomplete' }),
  ], [{ code: 'lactose' }, { code: 'soja' }], { minimum: 2 })
  assert.deepEqual([r.connus, r.avecSuivi], [3, 2])
  assert.deepEqual(r.parCategorie.map((l) => [l.categorie.code, l.n]), [['soja', 2], ['lactose', 1]])
  assert.deepEqual(r.caches.map((l) => [l.categorie.code, l.part]), [['soja', 0.5]])
  assert.deepEqual(r.parForme.map((f) => [f.forme, f.n, f.parts.lactose]), [['comprime', 2, 0.5], ['gelule', 1, 0]])
  assert.deepEqual([pourcent(0), pourcent(0.004), pourcent(0.456)], ['0 %', '< 1 %', '46 %'])
})

test('recherche : accents ignorés, début du nom en premier', () => {
  const meds = [med('1', 'ESOMEPRAZOLE X'), med('2', 'OMÉPRAZOLE X'), med('3', 'AUTRE')]
  assert.deepEqual(cis(rechercher(meds, 'omeprazole')), ['2', '1'])
  assert.deepEqual(rechercher(meds, 'o'), [])
})

test('composition rangée par partie, dans l’ordre', () => {
  const r = parParties([{ partie: 'Noyau', libelle: 'a' }, { partie: 'Noyau', libelle: 'b' }, { partie: null, libelle: 'c' }])
  assert.deepEqual(r.map((p) => [p.titre, p.lignes.length]), [['Noyau', 2], ['', 1]])
})

test('textes', () => {
  assert.equal(enumerer(['a', 'b', 'c'], 'ni'), 'a, b ni c')
  assert.equal(dateEnClair('2026-12-14'), '14 décembre 2026')
  assert.equal(dateEnClair('2027-01-01'), '1er janvier 2027')
  assert.equal(dateEnClair(null), '')
  assert.equal(echapper('<a href="x">'), '&#60;a href=&#34;x&#34;&#62;')
})
