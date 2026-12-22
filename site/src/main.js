import '@fontsource-variable/bricolage-grotesque/wght.css'
import '@fontsource-variable/nunito-sans/wght.css'
import './style.css'
import { chargerDonnees } from './donnees.js'
import { activerMouvements } from './mouvements.js'
import { profil } from './profil.js'
import { activerRelief } from './relief/index.js'
import { activerAccueil, MOPRAL, vueAccueil } from './vues/accueil.js'
import { vueAPropos } from './vues/apropos.js'
import { vueChiffres } from './vues/chiffres.js'
import { activerComparaison, vueComparaison } from './vues/comparaison.js'
import { activerPipeline } from './vues/pipeline.js'
import { activerExcipient, vueExcipient } from './vues/excipient.js'
import { activerFace, vueFace } from './vues/face.js'
import { vueFiche } from './vues/fiche.js'
import { creerFenetreProfil, message } from './vues/gabarit.js'

const app = document.querySelector('#app')

async function demarrer() {
  app.innerHTML = message('Excipedia', 'Chargement des données…', 'contente')

  const donnees = await chargerDonnees()
  profil.limiter(donnees.categories.map((c) => c.code))
  const ouvrirProfil = creerFenetreProfil(donnees)
  let tour = 0

  // `nouvellePage` est faux quand la même page est redessinée (excipient coché, filtre…) :
  // ni animations d'entrée, ni retour en haut, et le bouton utilisé garde le focus.
  async function afficher(nouvellePage) {
    const monTour = ++tour
    const adresse = new URLSearchParams(location.search)
    const cis = adresse.get('med')
    const code = adresse.get('compare')
    const autre = adresse.get('avec')
    const excipient = adresse.get('excipient')
    const accueil = !adresse.has('about') && !adresse.has('chiffres') && !cis && !excipient

    let vue
    if (adresse.has('about')) vue = { titre: 'À propos', html: await vueAPropos(donnees) }
    else if (adresse.has('chiffres')) vue = { titre: 'Chiffres clés', html: vueChiffres(donnees) }
    else if (excipient) vue = await vueExcipient(donnees, excipient)
    else if (cis && code && autre) vue = await vueFace(donnees, code, cis, autre)
    else if (cis && code) vue = await vueComparaison(donnees, code, cis)
    else if (cis) vue = await vueFiche(donnees, cis)
    else vue = { titre: 'Comparateur d’excipients', html: vueAccueil(donnees) }
    if (monTour !== tour) return // une page plus récente a été demandée entre-temps

    const actif = app.contains(document.activeElement) ? document.activeElement : null
    const repere = actif?.id ? `#${actif.id}` : actif?.dataset.categorie ? `[data-categorie="${actif.dataset.categorie}"]` : null

    document.title = accueil ? `Excipedia — ${vue.titre}` : `${vue.titre} — Excipedia`
    app.classList.toggle('calme', !nouvellePage)
    app.innerHTML = vue.html

    activerMouvements(app, nouvellePage)
    activerRelief(app, { codes: donnees.parCis.get(MOPRAL)?.presences ?? new Map() })
    if (accueil) activerAccueil(app, donnees, nouvellePage)
    if (adresse.has('about')) activerPipeline(app)
    if (code) activerComparaison(app, () => afficher(false))
    if (autre) activerFace(app)
    if (excipient) activerExcipient(app, donnees, excipient, nouvellePage)
    if (!nouvellePage && repere) app.querySelector(repere)?.focus({ preventScroll: true })
  }

  async function aller(url) {
    history.pushState(null, '', url)
    await afficher(true)
    const cible = location.hash && document.getElementById(location.hash.slice(1))
    if (cible) cible.scrollIntoView()
    else scrollTo(0, 0)
  }

  app.addEventListener('click', (e) => {
    if (e.target.closest('[data-ouvrir-profil]')) {
      ouvrirProfil()
      return
    }

    const categorie = e.target.closest('[data-categorie]')
    if (categorie) {
      profil.basculer(categorie.dataset.categorie)
      return
    }

    // Les liens restent de vrais liens : nouvel onglet, clic du milieu et copie fonctionnent.
    const lien = e.target.closest('a[data-lien]')
    if (!lien || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    aller(lien.href).catch(echec)
  })

  profil.surChangement(() => afficher(false).catch(echec))
  window.addEventListener('popstate', () => afficher(true).catch(echec))

  await afficher(true)
  if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView()
}

function echec(erreur) {
  console.error(erreur)
  app.innerHTML = message('Une erreur est survenue', `Rechargez la page pour réessayer. Détail : ${erreur.message}`, 'embetee')
}

demarrer().catch(echec)
