// Remplace deux dessins par des modèles 3D : la gélule de l'accueil et la mascotte du pied de page.
// Three.js n'est téléchargé qu'à l'approche du dessin. Sans 3D (appareil incompatible, « réduire les animations »,
// économie de données, panne), le dessin reste en place.
const calme = matchMedia('(prefers-reduced-motion: reduce)')

const MODELES = [
  { ou: '.accueil-dessin', charger: () => import('./gelule.js') },
  { ou: '.mascotte-pied', charger: () => import('./mascotte.js') },
]

let page
let observateur

export function activerRelief(racine, contexte) {
  page = { racine, contexte }
  observateur?.disconnect()
  if (calme.matches || navigator.connection?.saveData || !window.WebGL2RenderingContext) return

  observateur = new IntersectionObserver((entrees) => {
    for (const { isIntersecting, target } of entrees) {
      if (!isIntersecting) continue
      observateur.unobserve(target)
      preparer(MODELES.find((m) => target.matches(m.ou)))
    }
  }, { rootMargin: '300px' })

  for (const modele of MODELES) {
    const place = racine.querySelector(modele.ou)
    if (!place || modele.enPanne) continue
    // La page est redessinée à chaque choix : un modèle déjà prêt reprend sa place tout de suite.
    if (modele.pret) modele.pret.monter(place, contexte)
    else observateur.observe(place)
  }
}

async function preparer(modele) {
  if (modele.enCours) return
  modele.enCours = true
  try {
    const { creer } = await modele.charger()
    modele.pret = await creer(() => {
      modele.enPanne = true
      modele.pret?.demonter()
      modele.pret = null
    })
    // La page a pu changer pendant le téléchargement.
    const place = page.racine.querySelector(modele.ou)
    if (place && !calme.matches) modele.pret.monter(place, page.contexte)
  } catch (erreur) {
    modele.enPanne = true
    console.warn('3D indisponible, le dessin reste affiché.', erreur)
  }
}

calme.addEventListener('change', () => {
  if (!page) return
  if (calme.matches) MODELES.forEach((m) => m.pret?.demonter())
  activerRelief(page.racine, page.contexte)
})
