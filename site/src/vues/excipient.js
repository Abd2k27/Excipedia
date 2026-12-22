// Une page par excipient suivi : pourquoi, sous quels noms, dans quels médicaments.
import { TEXTES } from '../excipients.js'
import { dessin } from '../illustrations.js'
import {
  TEXTE_PRESENCE, echapper, estCertaine, nom, nomAvecArticle, nombre, nomsFrequents, normaliser, pluriel,
} from '../logique.js'
import { profil } from '../profil.js'
import { DISPONIBILITE, introuvable, lienExcipient, lienFiche, page } from './gabarit.js'

const PAS = 30
const MAX_NOMS = 12

export async function vueExcipient(donnees, code) {
  const categorie = donnees.categories.find((c) => c.code === code)
  if (!categorie) return { titre: 'Page introuvable', html: introuvable(donnees) }

  const { lignes, groupes, groupesAvecChoix } = await donnees.excipient(code)
  const textes = TEXTES[code] ?? { racines: [normaliser(nom(categorie))], pourquoi: categorie.note, piege: '' }
  const noms = nomsFrequents(lignes, textes.racines)
  const total = donnees.nombres.get(code) ?? 0
  const evite = profil.codes.has(code)
  const autres = donnees.categories.filter((c) => c.code !== code)

  const html = page(donnees, `
    <div class="cadre titre-page">
      <a href="./#excipients" data-lien>Tous les excipients</a>
      <div class="excipient-titre">
        <span class="excipient-dessin anime">${dessin(code, 96)}</span>
        <h1>${echapper(categorie.libelle)}</h1>
      </div>
      <p class="chapeau">${echapper(textes.pourquoi)}</p>
      <button type="button" class="filtre sans-dessin" data-categorie="${code}" aria-pressed="${evite}">${evite ? 'Dans ma liste à éviter' : 'Ajouter à ma liste à éviter'}</button>
    </div>`, `
    <section class="cadre bloc">
      <dl class="chiffres sans-marge">
        <div data-apparait><dt>${total > 1 ? 'médicaments concernés' : 'médicament concerné'}, sur ${nombre(donnees.medicaments.length)}</dt><dd>${nombre(total)}</dd></div>
        ${groupes > 0 ? `<div data-apparait><dt>${groupes > 1 ? 'groupes' : 'groupe'} de génériques où on en trouve</dt><dd>${nombre(groupes)}</dd></div>
        <div data-apparait><dt>${groupesAvecChoix > 1 ? 'groupes' : 'groupe'} avec un équivalent disponible où on n’en a pas trouvé</dt><dd>${nombre(groupesAvecChoix)}</dd></div>` : ''}
      </dl>
      <p>Ces chiffres disent si l’excipient est présent, pas en quelle quantité. « Pas trouvé » n’est pas une garantie :
        en cas d’allergie ou d’intolérance, demandez à votre pharmacien.</p>
    </section>
    <section class="creme">
      <div class="cadre bloc">
        <h2>Les noms à repérer</h2>
        ${noms.length > 0 ? `
          <ul class="noms">
            ${noms.slice(0, MAX_NOMS).map((n) => `<li data-apparait><strong>${echapper(n.nom.replace(/^./, (l) => l.toUpperCase()))}</strong><span>${pluriel(n.n, 'médicament')}</span></li>`).join('')}
          </ul>
          <p>Les noms les plus courants dans les compositions officielles. Cette liste n’est pas complète.</p>` : ''}
        ${textes.piege ? `<div class="piege" data-apparait><h3>Bon à savoir</h3><p>${echapper(textes.piege)}</p></div>` : ''}
      </div>
    </section>
    <section class="cadre bloc">
      <h2>Les médicaments qui contiennent ${echapper(nomAvecArticle(categorie))}</h2>
      <p>Y compris dans un mélange, sous forme de traces possibles ou signalés par l’ANSM. Ouvrez une fiche pour voir ses équivalents.</p>
      <label class="lu-seulement" for="filtre-medicaments">Chercher dans ces médicaments</label>
      <input id="filtre-medicaments" class="champ" type="search" placeholder="Médicament ou laboratoire" autocomplete="off">
      <p id="compte-medicaments" role="status"></p>
      <ul class="resultats liste-medicaments"></ul>
      <button type="button" class="bouton" data-plus>Voir plus</button>
    </section>
    <section class="creme">
      <div class="cadre bloc">
        <h2 class="petit">Les autres excipients suivis</h2>
        <div class="absents">
          ${autres.map((c) => `<a class="absent-puce anime" href="${lienExcipient(c.code)}" data-lien>${dessin(c.code, 30)}${echapper(c.libelle)}</a>`).join('')}
        </div>
      </div>
    </section>`)

  return { titre: categorie.libelle, html }
}

// Gardé quand la page se redessine (excipient ajouté à la liste), oublié sur une nouvelle page.
let saisie = ''
let limite = PAS

export function activerExcipient(racine, { medicaments }, code, nouvellePage) {
  const champ = racine.querySelector('#filtre-medicaments')
  if (!champ) return
  const liste = racine.querySelector('.liste-medicaments')
  const plus = racine.querySelector('[data-plus]')
  const compte = racine.querySelector('#compte-medicaments')

  if (nouvellePage) {
    saisie = ''
    limite = PAS
  }
  champ.value = saisie

  const rang = { DISPONIBLE: 0, PARTIELLE: 1, INDISPONIBLE: 2 }
  const concernes = medicaments
    .filter((m) => m.presences.has(code))
    .sort((a, b) => (rang[a.disponibilite] ?? 3) - (rang[b.disponibilite] ?? 3))

  function afficher() {
    const mots = normaliser(saisie).split(/\s+/).filter(Boolean)
    const trouves = concernes.filter((m) => mots.every((mot) => m.recherche.includes(mot)))
    const visibles = trouves.slice(0, limite)

    liste.hidden = visibles.length === 0
    liste.innerHTML = visibles.map((m) => {
      const { presence, libelles } = m.presences.get(code)
      return `
        <li><a href="${lienFiche(m.cis)}" data-lien>
          <strong>${echapper(m.denomination)}</strong>
          <span>${echapper(m.titulaire)}${m.disponibilite === 'DISPONIBLE' ? '' : ` · ${DISPONIBILITE[m.disponibilite] ?? 'Disponibilité inconnue'}`}</span>
          <span>${TEXTE_PRESENCE[presence] ?? echapper(presence)}${estCertaine(presence) ? '' : ', à vérifier'} : ${echapper(libelles)}</span>
        </a></li>`
    }).join('')
    compte.textContent = trouves.length === 0
      ? 'Aucun médicament de cette liste ne correspond. Ce n’est pas une garantie d’absence.'
      : `${pluriel(trouves.length, 'médicament')}${trouves.length > visibles.length ? `, ${nombre(visibles.length)} affichés` : ''}`
    plus.hidden = trouves.length <= visibles.length
  }

  champ.addEventListener('input', () => {
    saisie = champ.value
    limite = PAS
    afficher()
  })
  plus.addEventListener('click', () => {
    const premierNouveau = limite
    limite += PAS
    afficher()
    // Au clavier, on continue là où la liste s'allonge.
    liste.children[premierNouveau]?.querySelector('a').focus({ preventScroll: true })
  })
  afficher()
}
