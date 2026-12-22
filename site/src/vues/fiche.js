import { dessin, mascotte } from '../illustrations.js'
import {
  TEXTE_PRESENCE, categoriesEvitees, comparer, compositionConnue, dateEnClair, echapper, enumerer,
  estCertaine, nom, nomAvecArticle, pluriel,
} from '../logique.js'
import { profil } from '../profil.js'
import { lienRcp, partiesComposition } from './composition.js'
import { DISPONIBILITE, introuvable, lienComparaison, lienExcipient, page } from './gabarit.js'

export async function vueFiche(donnees, cis) {
  const medicament = donnees.parCis.get(cis)
  if (!medicament) return { titre: 'Page introuvable', html: introuvable(donnees) }

  const [excipients, liens] = await Promise.all([donnees.composition(cis), donnees.groupesDe(cis)])
  const groupes = await Promise.all(liens.filter((g) => g.comparable).map((g) => donnees.groupe(g.code_groupe)))
  const connue = compositionConnue(medicament)

  const details = [
    medicament.titulaire,
    medicament.libelle_atc,
    liens.some((l) => l.role === 'REFERENCE') ? 'Médicament de référence' : '',
    DISPONIBILITE[medicament.disponibilite] ?? 'Disponibilité inconnue',
  ].filter(Boolean)

  const html = page(donnees, `
    <div class="cadre titre-page">
      <a href="./" data-lien data-retour>Nouvelle recherche</a>
      <h1>${echapper(medicament.denomination)}</h1>
      <p class="chapeau">${details.map(echapper).join(' · ')}</p>
    </div>`, `
    ${reponse(donnees, medicament, groupes, connue)}
    ${suivis(donnees, medicament, connue)}
    ${composition(medicament, excipients)}`)

  return { titre: medicament.denomination, html }
}

// Le grand encadré : la réponse à « puis-je le prendre en évitant mes excipients ? », sans jamais dire « sans danger ».
function reponse({ categories }, medicament, groupes, connue) {
  const evites = profil.codes
  const trouves = categories.filter((c) => categoriesEvitees(medicament.presences, evites).includes(c.code))
  const noms = (liste) => echapper(enumerer(liste.map(nomAvecArticle)))
  const selon = (test) => trouves.filter((c) => test(medicament.presences.get(c.code).presence))
  const certains = selon(estCertaine)
  const signales = selon((presence) => presence === 'ansm_seulement')
  const possibles = selon((presence) => presence === 'trace')

  let titre
  let texte = ''
  let humeur = ''

  if (trouves.length > 0) {
    humeur = 'embetee'
    // Du plus sûr au moins sûr : le premier fait le titre, les autres suivent en dessous.
    const phrases = [
      certains.length > 0 && `Contient ${noms(certains)}`,
      signales.length > 0 && `L’ANSM signale ${noms(signales)}`,
      possibles.length > 0 && `Peut contenir des traces : ${enumerer(possibles.map((c) => echapper(nom(c))))}`,
    ].filter(Boolean)
    titre = `${phrases[0]}, que vous évitez`
    texte = phrases.slice(1).map((phrase) => `${phrase}. `).join('')
    if (signales.length > 0) {
      texte += connue
        ? 'La liste des excipients du RCP ne le montre pas : vérifiez avec votre pharmacien.'
        : 'Excipedia n’a pas pu lire la liste complète des excipients : consultez le RCP.'
    } else if (possibles.length > 0) texte += 'Demandez conseil à votre pharmacien.'
  } else if (!connue) {
    titre = 'Composition inconnue d’Excipedia'
    texte = 'La liste des excipients n’a pas pu être lue. Il faut consulter le RCP officiel.'
  } else if (evites.size === 0) {
    humeur = 'contente'
    titre = 'Quels excipients évitez-vous ?'
    texte = 'Choisissez-les une fois : chaque fiche vous dira s’ils sont présents, et quels équivalents ne les citent pas.'
  } else {
    titre = 'Aucun des excipients que vous évitez n’a été trouvé'
    texte = 'Absent de la composition officielle ne veut pas dire garanti sans. En cas d’allergie, demandez à votre pharmacien.'
  }

  return `
    <section class="cadre">
      <div class="reponse ${trouves.length > 0 ? 'alerte' : ''}" data-apparait>
        ${humeur ? mascotte(humeur, 104) : ''}
        <div class="reponse-texte"><h2>${titre}</h2>${texte ? `<p>${texte}</p>` : ''}</div>
        <div class="reponse-actions">
          ${evites.size === 0 ? '<button type="button" class="bouton" data-ouvrir-profil>Choisir mes excipients</button>' : ''}
          ${groupes.map((g) => boutonGroupe(medicament, g, evites, groupes.length > 1)).join('')}
          ${!connue ? lienRcp(medicament, 'Lire le RCP officiel') : ''}
        </div>
      </div>
    </section>`
}

function boutonGroupe(medicament, groupe, evites, plusieurs) {
  const { sans, avec, inconnus } = comparer(groupe.membres, evites, { masquerIndisponibles: true, sauf: medicament.cis })
  const total = sans.length + avec.length + inconnus.length
  let texte
  if (total === 0) texte = 'Voir le groupe (aucun autre disponible)'
  else if (evites.size === 0) texte = `Comparer ${pluriel(total, 'équivalent')}`
  else if (sans.length === 0) texte = 'Comparer (aucun ne réunit vos critères)'
  else texte = `Voir ${pluriel(sans.length, 'équivalent')} sans ${evites.size > 1 ? 'ces excipients' : 'cet excipient'}`

  return `
    <div class="vers-groupe">
      <a class="bouton" href="${lienComparaison(medicament.cis, groupe.code_groupe)}" data-lien>${texte}</a>
      ${plusieurs ? `<small>${echapper(groupe.libelle)}</small>` : ''}
    </div>`
}

function suivis({ categories }, medicament, connue) {
  const presents = categories.filter((c) => medicament.presences.has(c.code))
  const absents = categories.filter((c) => !medicament.presences.has(c.code))

  return `
    <section class="cadre bloc" data-apparait>
      <h2>Les ${categories.length} excipients suivis</h2>
      ${presents.length > 0 ? `
        <div class="tuiles">
          ${presents.map((c) => {
            const { presence, libelles } = medicament.presences.get(c.code)
            return `
              <div class="tuile anime souleve ${profil.codes.has(c.code) ? 'evite' : ''}" title="${echapper(c.note)}">
                <span class="tuile-dessin">${dessin(c.code, 46)}</span>
                <span><a href="${lienExcipient(c.code)}" data-lien><strong>${echapper(c.libelle)}</strong></a><br>${TEXTE_PRESENCE[presence] ?? echapper(presence)}<br>${echapper(libelles)}</span>
              </div>`
          }).join('')}
        </div>` : ''}
      <div class="absents">
        <strong>${connue ? 'Non trouvés :' : 'On ne sait pas pour :'}</strong>
        ${absents.map((c) => `<a class="absent-puce anime" href="${lienExcipient(c.code)}" data-lien title="${echapper(c.note)}">${dessin(c.code, 30)}${echapper(c.libelle)}</a>`).join('')}
      </div>
    </section>`
}

function composition(medicament, excipients) {
  const date = dateEnClair(medicament.date_rcp)
  return `
    <section class="creme">
      <div class="cadre bloc">
        <div class="titre-et-lien">
          <h2>Composition complète</h2>
          ${lienRcp(medicament, date ? `Lire le RCP officiel du ${date}` : 'Lire le RCP officiel')}
        </div>
        ${partiesComposition(medicament, excipients)}
      </div>
    </section>`
}
