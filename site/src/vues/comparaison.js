import { dessin, mascotte } from '../illustrations.js'
import { TEXTE_PRESENCE, comparer, compositionConnue, echapper, enumerer, nom, pluriel } from '../logique.js'
import { profil } from '../profil.js'
import { DISPONIBILITE, introuvable, lienExcipient, lienFace, lienFiche, page } from './gabarit.js'

let masquerIndisponibles = true

export async function vueComparaison(donnees, code, cis) {
  const groupe = await donnees.groupe(code)
  const courant = groupe?.membres.find((m) => m.cis === cis)
  if (!courant) return { titre: 'Page introuvable', html: introuvable(donnees) }

  // Une colonne par excipient suivi présent dans le groupe ; les autres n'apprendraient rien.
  const colonnes = donnees.categories.filter((c) => groupe.membres.some((m) => m.presences.has(c.code)))
  const evites = new Set(colonnes.filter((c) => profil.codes.has(c.code)).map((c) => c.code))
  const { sans, avec, inconnus } = comparer(groupe.membres, evites, { masquerIndisponibles, sauf: cis })
  const nomsEvites = colonnes.filter((c) => evites.has(c.code)).map(nom)
  const absents = donnees.categories.length - colonnes.length

  const versFace = (autre) => lienFace(cis, code, autre.cis)

  let titreSans = nomsEvites.length > 0
    ? `${pluriel(sans.length, 'équivalent')} sans ${enumerer(nomsEvites, 'ni')}`
    : `${pluriel(sans.length, 'équivalent')} à comparer`
  if (sans.length === 0) {
    titreSans = nomsEvites.length > 0 ? 'Aucun équivalent ne réunit tous vos critères' : 'Aucun autre équivalent à comparer'
  }

  const html = page(donnees, `
    <div class="cadre titre-page">
      <a href="${lienFiche(cis)}" data-lien>Retour au médicament</a>
      <h1>Les équivalents de ${echapper(courant.denomination)}</h1>
      ${colonnes.length > 0 ? `
        <div class="filtres" role="group" aria-label="Excipients à éviter">
          <strong>J’évite</strong>
          ${colonnes.map((c) => `
            <button type="button" class="filtre anime" data-categorie="${c.code}" aria-pressed="${evites.has(c.code)}" title="${echapper(c.note)}">
              ${dessin(c.code, 32)}${echapper(c.libelle)}
            </button>`).join('')}
        </div>` : ''}
      <label class="case"><input type="checkbox" id="masquer" ${masquerIndisponibles ? 'checked' : ''}>Masquer les médicaments indisponibles</label>
      <p>${phraseGroupe(groupe, colonnes.length, absents)}</p>
    </div>`, `
    <section class="cadre">
      <div class="votre-medicament" data-apparait>
        <h2 class="petit">Votre médicament</h2>
        ${tableau([courant], colonnes, evites)}
      </div>
    </section>
    <section class="cadre bloc serre">
      <h2 aria-live="polite">${echapper(titreSans)}</h2>
      ${nomsEvites.length > 0 && sans.length > 0 ? '<p>« Sans » veut dire : non trouvé dans la composition officielle. Ce n’est pas une garantie.</p>' : ''}
      ${sans.length > 0 ? tableau(sans, colonnes, evites, versFace) : ''}
      ${sans.length === 0 && nomsEvites.length > 0 ? `
        <div class="conseil">${mascotte('embetee', 84)}
          <p>${nomsEvites.length > 1 ? 'Retirez un excipient pour voir les compromis possibles, et parlez-en' : 'Parlez-en'} à votre pharmacien.</p>
        </div>` : ''}
      ${avec.length > 0 ? `
        <h2>${pluriel(avec.length, 'autre')} ${avec.length > 1 ? 'contiennent' : 'contient'} un excipient que vous évitez</h2>
        ${tableau(avec, colonnes, evites, versFace)}` : ''}
      ${inconnus.length > 0 ? `
        <h2>${pluriel(inconnus.length, 'équivalent')} à la composition inconnue</h2>
        <p>Excipedia n’a pas pu lire leur liste d’excipients : consultez leur RCP.</p>
        ${tableau(inconnus, colonnes, evites, versFace)}` : ''}
    </section>`)

  return { titre: `Équivalents de ${courant.denomination}`, html }
}

function phraseGroupe(groupe, presents, absents) {
  const connus = groupe.membres.filter(compositionConnue).length
  const total = pluriel(groupe.membres.length, 'médicament')
  const lus = connus === groupe.membres.length ? total : `${total}, dont ${connus} à la composition connue`
  if (presents === 0) return `Groupe générique officiel de ${lus}. Aucun des ${absents} excipients suivis n’y a été trouvé.`
  return `Groupe générique officiel de ${lus}. ` + (absents > 0
    ? `Les ${absents} autres excipients suivis n’y ont pas été trouvés.`
    : 'Tous les excipients suivis s’y trouvent.')
}

// `versFace` : adresse de la comparaison côte à côte, absente pour le médicament consulté.
function tableau(membres, colonnes, evites, versFace) {
  return `
    <div class="defile">
      <table class="comparaison">
        <thead><tr>
          <th scope="col">Médicament</th><th scope="col">Disponibilité</th>
          ${colonnes.map((c) => `<th scope="col"><a href="${lienExcipient(c.code)}" data-lien>${dessin(c.code, 34)}${echapper(c.libelle)}</a></th>`).join('')}
        </tr></thead>
        <tbody>
          ${membres.map((m) => `
            <tr>
              <th scope="row"><a href="${lienFiche(m.cis)}" data-lien>${echapper(m.denomination)}</a>
                <span>${echapper(m.titulaire)}${m.role === 'REFERENCE' ? ', référence' : ''}</span>
                ${versFace ? `<a class="vers-face" href="${versFace(m)}" data-lien aria-label="Côte à côte avec ${echapper(m.denomination)}">Côte à côte</a>` : ''}</th>
              <td class="dispo">${DISPONIBILITE[m.disponibilite] ?? 'Non renseignée'}</td>
              ${colonnes.map((c) => cellule(m, c, evites)).join('')}
            </tr>`).join('')}
        </tbody>
      </table>
    </div>`
}

function cellule(membre, categorie, evites) {
  const trouve = membre.presences.get(categorie.code)
  const nomCourt = `<span class="nom-mobile">${echapper(categorie.libelle)} : </span>`
  if (trouve) {
    const type = evites.has(categorie.code) ? 'evite' : 'present'
    return `<td class="trouve"><span class="etat ${type}" title="${echapper(trouve.libelles)}">${nomCourt}${TEXTE_PRESENCE[trouve.presence] ?? echapper(trouve.presence)}</span></td>`
  }
  if (!compositionConnue(membre)) return `<td class="trouve"><span class="etat inconnu">${nomCourt}Inconnu</span></td>`
  return '<td class="non-trouve">Non trouvé</td>'
}

export function activerComparaison(racine, redessiner) {
  racine.querySelector('#masquer')?.addEventListener('change', (e) => {
    masquerIndisponibles = e.target.checked
    redessiner()
  })
}
