// Règles de comparaison et textes : fonctions pures, testées par `npm test`.

export const VERSION_FORMAT = 2

// « du lactose », « de l'alcool »… Une catégorie absente d'ici s'affiche avec son libellé.
const NOMS = {
  lactose: ['lactose', 'du lactose'],
  gelatine: ['gélatine', 'de la gélatine'],
  ethanol: ['alcool', 'de l’alcool'],
  aspartame: ['aspartame', 'de l’aspartame'],
  arachide: ['arachide', 'de l’arachide'],
  soja: ['soja', 'du soja'],
  ble: ['blé', 'du blé'],
  saccharose: ['saccharose', 'du saccharose'],
  sorbitol: ['sorbitol', 'du sorbitol'],
  parabenes: ['parabènes', 'des parabènes'],
  colorants_azoiques: ['colorants azoïques', 'des colorants azoïques'],
  dioxyde_de_titane: ['dioxyde de titane', 'du dioxyde de titane'],
}

export const nom = (categorie) => NOMS[categorie.code]?.[0] ?? categorie.libelle
export const nomAvecArticle = (categorie) => NOMS[categorie.code]?.[1] ?? `« ${categorie.libelle} »`

export function enumerer(mots, lien = 'et') {
  if (mots.length < 2) return mots.join('')
  return `${mots.slice(0, -1).join(', ')} ${lien} ${mots.at(-1)}`
}

export function pluriel(n, mot) {
  return `${nombre(n)} ${mot}${n > 1 ? 's' : ''}`
}

export const nombre = (n) => Number(n).toLocaleString('fr-FR')

export function normaliser(texte = '') {
  return texte.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
}

export function dateEnClair(date) {
  const [annee, mois, jour] = (date ?? '').split('-').map(Number)
  if (!annee || !mois || !jour) return ''
  const clair = new Date(annee, mois - 1, jour)
    .toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
  return jour === 1 ? clair.replace(/^1 /, '1er ') : clair
}

export function echapper(texte) {
  return String(texte ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)
}

// La liste des excipients n'est connue que si elle vient d'un RCP lu en entier.
export const compositionConnue = (medicament) =>
  medicament.source_composition === 'ansm' || medicament.source_composition === 'ema'

// Présence certaine, ou seulement possible (traces) ou signalée par l'ANSM sans être dans le RCP.
export const estCertaine = (presence) => presence === 'directe' || presence === 'melange'

export const TEXTE_PRESENCE = {
  directe: 'Contient',
  melange: 'Dans un mélange',
  trace: 'Trace possible',
  ansm_seulement: 'Signalé par l’ANSM',
}

// `presences` : Map code de catégorie → { presence, libelles }.
export function categoriesEvitees(presences, evites) {
  return [...evites].filter((code) => presences.has(code))
}

// Répartit les membres d'un groupe selon les catégories à éviter.
// Une présence l'emporte toujours, même si la composition est incomplète ; sans présence,
// un médicament à la composition incomplète est « inconnu », jamais « sans ».
export function comparer(membres, evites, { masquerIndisponibles = false, sauf = null } = {}) {
  const resultat = { sans: [], avec: [], inconnus: [] }

  for (const membre of membres) {
    if (membre.cis === sauf) continue
    if (masquerIndisponibles && membre.disponibilite === 'INDISPONIBLE') continue

    if (categoriesEvitees(membre.presences, evites).length > 0) resultat.avec.push(membre)
    else if (!compositionConnue(membre)) resultat.inconnus.push(membre)
    else resultat.sans.push(membre)
  }

  const rang = { DISPONIBLE: 0, PARTIELLE: 1, INDISPONIBLE: 2 }
  for (const liste of Object.values(resultat)) {
    liste.sort((a, b) =>
      (rang[a.disponibilite] ?? 3) - (rang[b.disponibilite] ?? 3) ||
      a.denomination.localeCompare(b.denomination, 'fr'))
  }

  return resultat
}

// Compare deux médicaments sur les catégories suivies, les seules aux noms vérifiés.
// Une absence ne compte que si la composition est connue ; sinon la catégorie est « incertaine ».
export function differences(a, b, categories) {
  const resultat = { enMoins: [], enPlus: [], communs: [], absents: [], incertains: [] }
  for (const categorie of categories) {
    const dansA = a.presences.has(categorie.code)
    const dansB = b.presences.has(categorie.code)
    if (dansA && dansB) resultat.communs.push(categorie)
    else if ((!dansA && !compositionConnue(a)) || (!dansB && !compositionConnue(b))) resultat.incertains.push(categorie)
    else if (dansA) resultat.enMoins.push(categorie)
    else if (dansB) resultat.enPlus.push(categorie)
    else resultat.absents.push(categorie)
  }
  return resultat
}

// Même nom à la casse, aux accents et à la ponctuation près. Des noms différents peuvent être des synonymes.
export const cleNom = (libelle) => normaliser(libelle).replace(/[^a-z0-9]+/g, ' ').trim()

// Les noms sous lesquels un excipient apparaît, du plus fréquent au plus rare.
// `lignes` : { cis, libelle, precision }, une par médicament et par nom ; un médicament compte une fois par nom.
// La précision est gardée quand c'est elle qui justifie le classement : « lécithine (de soja) ».
export function nomsFrequents(lignes, racines, { minimum = 3 } = {}) {
  const cite = (texte) => racines.some((racine) => cleNom(texte).includes(racine))
  const noms = new Map()

  for (const { cis, libelle, precision } of lignes) {
    const net = libelle.replace(/^[\s\-–−•*]+/, '').replace(/^(notamment )?(du |de la |de l['’])/i, '').trim()
    // Plusieurs ingrédients restés sur une même ligne du RCP : ce n'est pas un nom.
    if (/( et | - | – |, |enveloppe)/i.test(net)) continue
    const complet = precision && !cite(net) && cite(precision) ? `${net} (${precision.trim().replace(/^de /, '')})` : net
    const cle = cleNom(complet)
    if (!cle) continue
    const entree = noms.get(cle) ?? { cis: new Set(), ecritures: new Map() }
    entree.cis.add(cis)
    entree.ecritures.set(complet, (entree.ecritures.get(complet) ?? 0) + 1)
    noms.set(cle, entree)
  }

  return [...noms.values()]
    .filter((e) => e.cis.size >= minimum)
    .map((e) => ({ n: e.cis.size, nom: [...e.ecritures].sort((a, b) => b[1] - a[1])[0][0] }))
    .sort((a, b) => b.n - a.n || a.nom.localeCompare(b.nom, 'fr'))
}

// Tous les mots doivent être trouvés ; les noms qui commencent par la recherche passent devant
// (« omeprazole » donne OMEPRAZOLE avant ESOMEPRAZOLE).
export function rechercher(medicaments, saisie) {
  const terme = normaliser(saisie)
  if (terme.length < 2) return []
  const mots = terme.split(/\s+/)

  const rang = (m) => {
    if (m.recherche.startsWith(mots[0])) return 0
    return ` ${m.recherche}`.includes(` ${mots[0]}`) ? 1 : 2
  }

  return medicaments
    .filter((m) => mots.every((mot) => m.recherche.includes(mot)))
    .map((m) => [rang(m), m])
    .sort((a, b) => a[0] - b[0])
    .map(([, m]) => m)
}

// Regroupe la composition par partie (noyau, pelliculage, gélule…), dans l'ordre du RCP.
export function parParties(excipients) {
  const parties = new Map()
  for (const excipient of excipients) {
    const partie = excipient.partie || ''
    if (!parties.has(partie)) parties.set(partie, [])
    parties.get(partie).push(excipient)
  }
  return [...parties].map(([titre, lignes]) => ({ titre, lignes }))
}
