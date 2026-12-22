import { dessin, gelule, mascotte } from '../illustrations.js'
import { categoriesEvitees, echapper, enumerer, estCertaine, nom, nombre, pluriel, rechercher } from '../logique.js'
import { profil } from '../profil.js'
import { DISPONIBILITE, lienFiche, page } from './gabarit.js'

const MOPRAL = '64103828' // le médicament dessiné sur l'accueil
const EXEMPLES = ['MOPRAL 20 mg', 'Biogaran', 'Oméprazole']
const MAX_RESULTATS = 12

const LEGENDE = [
  ['present', 'Contient', 'Cité dans la composition officielle. Orange si vous l’évitez, gris sinon.'],
  ['present', 'Dans un mélange', 'Caché dans une encre, un pelliculage ou un arôme. Compte comme présent.'],
  ['present', 'Trace possible', 'Le RCP dit « peut contenir des traces de ». Compte comme présent.'],
  ['absent', 'Non trouvé', 'Absent de la composition lue. Ce n’est pas une garantie.'],
  ['inconnu', 'Inconnu', 'Composition incomplète : il faut lire le RCP.'],
]

export function vueAccueil(donnees) {
  const { categories, medicaments, nombres, groupesVariables, parCis } = donnees
  const classees = [...categories].sort((a, b) => (nombres.get(b.code) ?? 0) - (nombres.get(a.code) ?? 0))
  const maximum = nombres.get(classees[0]?.code) ?? 1

  return page(donnees, `
    <div class="cadre accueil">
      <div class="accueil-texte">
        <h1>Que contient vraiment votre médicament ?</h1>
        <p class="chapeau">Deux génériques ont la même substance active, mais pas toujours les mêmes excipients.
          Trouvez ceux qui évitent les vôtres.</p>
        <form class="recherche" role="search">
          <label class="lu-seulement" for="recherche">Médicament ou laboratoire</label>
          <input id="recherche" type="search" placeholder="Nom du médicament ou laboratoire" autocomplete="off">
          <button class="bouton souleve">Rechercher</button>
        </form>
        <p class="exemples">Par exemple
          ${EXEMPLES.map((e) => `<button type="button" class="pastille souleve" data-exemple="${e}">${e}</button>`).join('')}
        </p>
        <div id="resultats" aria-live="polite"></div>
      </div>
      <div class="accueil-dessin">${gelule(parCis.get(MOPRAL)?.presences ?? new Map())}</div>
    </div>`, `
    <section class="jaune">
      <div class="cadre chiffre">
        <strong class="grand-nombre">${nombre(groupesVariables)}</strong>
        <p>groupes de génériques où l’on trouve une version sans un excipient que d’autres contiennent.
          Changer de marque peut donc suffire à l’éviter.</p>
        ${mascotte('contente', 104)}
      </div>
    </section>
    <section id="excipients" class="cadre suivis">
      <div class="suivis-texte">
        <h2>${categories.length} excipients suivis</h2>
        <p>Nombre de médicaments qui en contiennent, sur ${nombre(medicaments.length)}.
          Cliquez sur un excipient pour l’éviter : il passe en orange.</p>
        <p>Votre liste reste dans votre navigateur : rien n’est envoyé.</p>
      </div>
      <div class="barres">
        ${classees.map(({ code, libelle, note }) => {
          const n = nombres.get(code) ?? 0
          const evite = profil.codes.has(code)
          return `
            <button type="button" class="barre-ligne anime" data-categorie="${code}" aria-pressed="${evite}" title="${echapper(note)}">
              ${dessin(code, 40)}
              <span class="barre-nom">${echapper(libelle)}</span>
              <span class="barre-fond"><span class="barre-pleine" style="width: ${(n / maximum * 100).toFixed(1)}%"></span></span>
              <span class="barre-nombre">${nombre(n)}</span>
            </button>`
        }).join('')}
      </div>
    </section>
    <section class="clair">
      <div class="cadre bloc">
        <h2>Comment lire les résultats</h2>
        <dl class="legende">
          ${LEGENDE.map(([type, terme, sens]) => `
            <div><dt><span class="etat ${type === 'present' ? 'evite' : type}">${terme}</span></dt><dd>${sens}</dd></div>`).join('')}
        </dl>
      </div>
    </section>`)
}

export function activerAccueil(racine, { medicaments, categories }, premierAffichage) {
  const champ = racine.querySelector('#recherche')
  const zone = racine.querySelector('#resultats')

  champ.value = new URLSearchParams(location.search).get('q') ?? ''
  // Pas sur écran tactile : le clavier cacherait la page.
  if (premierAffichage && !location.hash && matchMedia('(hover: hover)').matches) champ.focus({ preventScroll: true })

  function afficher() {
    // La recherche va dans l'adresse : le bouton Précédent ramène aux résultats.
    const url = new URL(location.href)
    if (champ.value.trim()) url.searchParams.set('q', champ.value.trim())
    else url.searchParams.delete('q')
    history.replaceState(history.state, '', url)

    if (champ.value.trim().length < 2) {
      zone.innerHTML = ''
      return
    }

    const trouves = rechercher(medicaments, champ.value)
    if (trouves.length === 0) {
      zone.innerHTML = '<p class="aucun">Aucun résultat. Essayez un autre nom de médicament ou de laboratoire.</p>'
      return
    }

    const reste = trouves.length - MAX_RESULTATS
    zone.innerHTML = `
      <ul class="resultats">
        ${trouves.slice(0, MAX_RESULTATS).map((m) => `
          <li><a href="${lienFiche(m.cis)}" data-lien>
            <strong>${echapper(m.denomination)}</strong>
            <span>${echapper(m.titulaire)}${m.disponibilite === 'DISPONIBLE' ? '' : ` · ${DISPONIBILITE[m.disponibilite] ?? 'Disponibilité inconnue'}`}</span>
            ${alerte(m)}
          </a></li>`).join('')}
      </ul>
      ${reste > 0 ? `<p>${pluriel(reste, 'autre')} : précisez le dosage ou le laboratoire.</p>` : ''}`
  }

  function alerte(m) {
    const codes = categoriesEvitees(m.presences, profil.codes)
    if (codes.length === 0) return ''
    const noms = categories.filter((c) => codes.includes(c.code)).map(nom)
    const certain = codes.some((code) => estCertaine(m.presences.get(code).presence))
    return `<span class="etat evite">${certain ? 'Contient' : 'À vérifier'} : ${echapper(enumerer(noms))}</span>`
  }

  champ.addEventListener('input', afficher)
  racine.querySelector('.recherche').addEventListener('submit', (e) => {
    e.preventDefault()
    afficher()
    zone.querySelector('a')?.focus()
  })
  racine.querySelectorAll('[data-exemple]').forEach((bouton) => {
    bouton.addEventListener('click', () => {
      champ.value = bouton.dataset.exemple
      afficher()
    })
  })
  if (champ.value) afficher()
}
