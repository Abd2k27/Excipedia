// La liste des excipients d'un médicament, rangée par partie : fiche et comparaison côte à côte.
import { categoriesEvitees, cleNom, compositionConnue, echapper, parParties } from '../logique.js'
import { profil } from '../profil.js'

export const lienRcp = (medicament, texte) => medicament.url_rcp && /^https?:/.test(medicament.url_rcp)
  ? `<a class="lien-rcp" href="${echapper(medicament.url_rcp)}" target="_blank" rel="noopener noreferrer">${texte}</a>`
  : ''

// `identiques` : noms (cleNom) présents aussi dans l'autre médicament ; `niveau` : niveau des titres de partie.
export function partiesComposition(medicament, excipients, { identiques = new Set(), niveau = 3 } = {}) {
  if (excipients.length === 0) {
    return compositionConnue(medicament) && medicament.sans_excipient
      ? '<p>Le RCP indique que ce médicament ne contient aucun excipient.</p>'
      : '<p>La liste des excipients n’a pas pu être lue. Consultez le RCP officiel.</p>'
  }

  // Les libellés à surligner : ceux qui justifient une catégorie évitée.
  const surligner = new Set(categoriesEvitees(medicament.presences, profil.codes)
    .flatMap((code) => (medicament.presences.get(code).libelles ?? '').split(';'))
    .map((l) => l.trim().toLowerCase()))
  const parties = parParties(excipients)

  return `
    <div class="parties">
      ${parties.map(({ titre, lignes }) => `
        <div class="partie" data-apparait>
          <h${niveau}>${echapper(titre || (parties.length > 1 ? 'Autres excipients' : 'Excipients'))}</h${niveau}>
          <ul>${lignes.map((ligne, i) => ligneExcipient(ligne, lignes[i - 1], surligner, identiques)).join('')}</ul>
        </div>`).join('')}
    </div>`
}

function ligneExcipient(ligne, precedente, surligner, identiques) {
  const evite = surligner.has(ligne.libelle.trim().toLowerCase())
  // Le mélange parent est presque toujours la ligne du dessus ; sinon, on le nomme.
  const parentVisible = precedente && (precedente.libelle === ligne.contenu_dans || precedente.contenu_dans === ligne.contenu_dans)
  const details = [
    ligne.numero_e,
    ligne.trace ? 'traces possibles' : '',
    ligne.contenu_dans && !parentVisible ? `dans ${ligne.contenu_dans}` : '',
    evite ? 'évité' : '',
    identiques.has(cleNom(ligne.libelle)) ? 'dans les deux' : '',
  ].filter(Boolean)

  return `
    <li class="${ligne.contenu_dans ? 'dans-melange' : ''} ${evite ? 'evite' : ''}">
      <span>${echapper(ligne.libelle)}${ligne.precision ? ` (${echapper(ligne.precision)})` : ''}</span>
      <span class="ligne-details">${echapper(details.join(', '))}</span>
    </li>`
}
