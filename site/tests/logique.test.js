import assert from 'node:assert/strict'
import test from 'node:test'
import { comparer, dateEnClair, echapper, enumerer, normaliser, parParties, rechercher } from '../src/logique.js'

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
