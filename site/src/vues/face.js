// Deux médicaments du même groupe, côte à côte : « on m'a changé de marque, qu'est-ce qui change ? »
import { dessin, mascotte } from '../illustrations.js'
import {
  TEXTE_PRESENCE, cleNom, compositionConnue, differences, echapper, enumerer, estCertaine, nom, nomAvecArticle,
} from '../logique.js'
import { profil } from '../profil.js'
import { lienRcp, partiesComposition } from './composition.js'
import { DISPONIBILITE, introuvable, lienComparaison, lienExcipient, lienFace, lienFiche, page } from './gabarit.js'

export async function vueFace(donnees, code, cis, autreCis) {
  const groupe = await donnees.groupe(code)
  const a = groupe?.membres.find((m) => m.cis === cis)
  const b = groupe?.membres.find((m) => m.cis === autreCis)
  if (!a || !b || a.cis === b.cis) return { titre: 'Page introuvable', html: introuvable(donnees) }

  const [compositionA, compositionB] = await Promise.all([donnees.composition(a.cis), donnees.composition(b.cis)])
  const ecarts = differences(a, b, donnees.categories)
  const quiChangent = [...ecarts.enMoins, ...ecarts.enPlus]

  const html = page(donnees, `
    <div class="cadre titre-page">
      <a href="${lienComparaison(a.cis, code)}" data-lien>Retour aux équivalents</a>
      <h1>Qu’est-ce qui change ?</h1>
      <div class="duo">
        ${carteMedicament('Votre médicament', a)}
        <span class="duo-fleche" aria-hidden="true"></span>
        ${carteMedicament('L’équivalent', b)}
      </div>
      <div class="duo-actions">
        <a class="pastille" href="${lienFace(b.cis, code, a.cis)}" data-lien>Inverser</a>
        <button type="button" class="pastille" data-copier>Copier le lien</button>
        <span role="status" data-copie></span>
      </div>
    </div>`, `
    ${reponse(donnees, a, b, ecarts)}
    <section class="cadre bloc">
      ${quiChangent.length > 0 ? `<h2>Ce qui change</h2>${tableau(quiChangent, a, b)}` : ''}
      ${ecarts.incertains.length > 0 ? `
        <h2>Ce qu’on ne sait pas</h2>
        <p>Excipedia n’a pas pu lire toute la composition : consultez le RCP officiel.</p>
        ${tableau(ecarts.incertains, a, b)}` : ''}
      ${ecarts.communs.length > 0 ? `<h2>Dans les deux</h2>${tableau(ecarts.communs, a, b)}` : ''}
      ${ecarts.absents.length > 0 ? `
        <div class="absents">
          <strong>Non trouvés dans les deux :</strong>
          ${ecarts.absents.map((c) => `<a class="absent-puce anime" href="${lienExcipient(c.code)}" data-lien title="${echapper(c.note)}">${dessin(c.code, 30)}${echapper(c.libelle)}</a>`).join('')}
        </div>` : ''}
    </section>
    <section class="creme">
      <div class="cadre bloc">
        <h2>Les deux compositions</h2>
        <p class="chapeau">Les fabricants n’écrivent pas toujours un ingrédient de la même façon : deux noms différents
          peuvent désigner le même. Seuls les noms identiques sont signalés.</p>
        <div class="compositions">
          ${colonne(a, compositionA, compositionB)}
          ${colonne(b, compositionB, compositionA)}
        </div>
      </div>
    </section>`)

  return { titre: `${a.denomination} et ${b.denomination}`, html }
}

function carteMedicament(role, medicament) {
  return `
    <div class="duo-carte">
      <span>${role}</span>
      <a href="${lienFiche(medicament.cis)}" data-lien>${echapper(medicament.denomination)}</a>
      <span>${echapper(medicament.titulaire)}<br>${DISPONIBILITE[medicament.disponibilite] ?? 'Disponibilité inconnue'}</span>
    </div>`
}

// « lactose et soja (trace possible) » : une présence incertaine est toujours dite.
function lister(categories, medicament) {
  return enumerer(categories.map((c) => {
    const { presence } = medicament ? medicament.presences.get(c.code) : {}
    const nuance = presence && !estCertaine(presence) ? ` (${TEXTE_PRESENCE[presence].replace(/^./, (l) => l.toLowerCase())})` : ''
    return nom(c) + nuance
  }))
}

function reponse({ categories }, a, b, { enMoins, enPlus, incertains }) {
  const morceaux = [
    enMoins.length > 0 && `${lister(enMoins)} en moins`,
    enPlus.length > 0 && `${lister(enPlus, b)} en plus`,
  ].filter(Boolean)
  let titre = morceaux.join(', ').replace(/^./, (l) => l.toUpperCase())
  if (!titre) {
    titre = incertains.length > 0
      ? `Composition inconnue pour ${enumerer([
        !compositionConnue(a) && 'votre médicament', !compositionConnue(b) && 'l’équivalent',
      ].filter(Boolean))}`
      : `Aucune différence trouvée sur les ${categories.length} excipients suivis`
  }

  const evites = categories.filter((c) => profil.codes.has(c.code) && b.presences.has(c.code))
  const certains = evites.filter((c) => estCertaine(b.presences.get(c.code).presence))
  const possibles = evites.filter((c) => !certains.includes(c))
  const phrases = [
    certains.length > 0 && `L’équivalent contient ${enumerer(certains.map(nomAvecArticle))}, que vous évitez.`,
    possibles.length > 0 && `À vérifier dans l’équivalent, car vous l’évitez : ${lister(possibles, b)}.`,
    enMoins.length > 0 && '« En moins » veut dire : non trouvé dans la composition officielle. Ce n’est pas une garantie.',
    incertains.length > 0 && (incertains.length === categories.length
      ? 'On ne peut pas dire ce qui change : consultez le RCP officiel ou votre pharmacien.'
      : `Pour ${incertains.length} des ${categories.length} excipients suivis, on ne sait pas : une des compositions est incomplète.`),
  ].filter(Boolean)

  return `
    <section class="cadre">
      <div class="reponse ${evites.length > 0 ? 'alerte' : ''}" data-apparait>
        ${evites.length > 0 ? mascotte('embetee', 104) : ''}
        <div class="reponse-texte"><h2>${echapper(titre)}</h2>${phrases.map((p) => `<p>${echapper(p)}</p>`).join('')}</div>
      </div>
    </section>`
}

function tableau(categories, a, b) {
  return `
    <table class="face">
      <thead><tr>
        <th scope="col">Excipient</th><th scope="col">Votre médicament</th><th scope="col">L’équivalent</th>
      </tr></thead>
      <tbody>
        ${categories.map((c) => `
          <tr>
            <th scope="row"><a href="${lienExcipient(c.code)}" data-lien>${dessin(c.code, 40)}${echapper(c.libelle)}</a></th>
            ${cellule(a, c)}${cellule(b, c)}
          </tr>`).join('')}
      </tbody>
    </table>`
}

function cellule(medicament, { code }) {
  const trouve = medicament.presences.get(code)
  if (trouve) {
    return `<td><span class="etat ${profil.codes.has(code) ? 'evite' : 'present'}">${TEXTE_PRESENCE[trouve.presence] ?? echapper(trouve.presence)}</span>
      <small>${echapper(trouve.libelles)}</small></td>`
  }
  return compositionConnue(medicament)
    ? '<td><span class="etat absent">Non trouvé</span></td>'
    : '<td><span class="etat inconnu">Inconnu</span></td>'
}

function colonne(medicament, excipients, autres) {
  const identiques = new Set(autres.map((e) => cleNom(e.libelle)))
  return `
    <div class="composition">
      <h3>${echapper(medicament.denomination)}</h3>
      ${lienRcp(medicament, 'Lire le RCP officiel')}
      ${partiesComposition(medicament, excipients, { identiques, niveau: 4 })}
    </div>`
}

export function activerFace(racine) {
  const etat = racine.querySelector('[data-copie]')
  racine.querySelector('[data-copier]')?.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(location.href)
      etat.textContent = 'Lien copié. Votre liste d’excipients n’est pas dedans.'
    } catch {
      etat.textContent = 'Copie impossible : prenez l’adresse en haut du navigateur.'
    }
  })
}
