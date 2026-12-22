// Ce que la gélule et la mascotte ont en commun : caméra, lumière, matière brillante, boucle d'affichage.
import {
  CanvasTexture, Color, DirectionalLight, DoubleSide, LatheGeometry, MeshPhysicalMaterial, PerspectiveCamera,
  PMREMGenerator, Scene, SRGBColorSpace, Vector2, WebGLRenderer,
} from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'

export const ENCRE = '#10221d'
export const BRUN = '#b5502f'
export const ROSE = '#f2b8a0'

// `hauteur` : ce que la caméra voit de haut en bas, en unités du modèle (1 = rayon de la gélule).
export function creerScene(hauteur, surPanne) {
  const rendu = new WebGLRenderer({ alpha: true, antialias: true })
  rendu.setPixelRatio(Math.min(devicePixelRatio, 2))
  const toile = rendu.domElement
  toile.addEventListener('webglcontextlost', surPanne)

  const scene = new Scene()
  const generateur = new PMREMGenerator(rendu)
  scene.environment = generateur.fromScene(new RoomEnvironment(), 0.04).texture
  scene.environmentIntensity = 0.5
  generateur.dispose()
  const soleil = new DirectionalLight('#fff4dc', 1.5)
  soleil.position.set(-3, 6, 7)
  scene.add(soleil)

  const angle = 28
  const camera = new PerspectiveCamera(angle, 1, 0.1, 60)
  camera.position.z = hauteur / 2 / Math.tan(angle * Math.PI / 360)

  let image
  let demande
  let avant
  let visible = false

  function tour(maintenant) {
    // Après une pause, on ne rattrape pas le temps perdu.
    const duree = Math.min((maintenant - avant) / 1000, 0.05)
    avant = maintenant
    image(duree, maintenant / 1000)
    rendu.render(scene, camera)
    demande = requestAnimationFrame(tour)
  }
  function regler() {
    cancelAnimationFrame(demande)
    if (!visible) return
    avant = performance.now()
    demande = requestAnimationFrame(tour)
  }

  // Hors de l'écran, plus rien n'est calculé.
  new IntersectionObserver((entrees) => {
    visible = entrees.at(-1).isIntersecting
    regler()
  }).observe(toile)

  let surTaille
  new ResizeObserver(() => {
    const { clientWidth: l, clientHeight: h } = toile
    if (!l || !h) return
    rendu.setSize(l, h, false)
    camera.aspect = l / h
    camera.updateProjectionMatrix()
    surTaille?.(l, h)
    rendu.render(scene, camera)
  }).observe(toile)

  return {
    scene, camera, toile,
    animer(fonction, taille) {
      image = fonction
      surTaille = taille
    },
  }
}

export function matiere(couleur, options) {
  const m = new MeshPhysicalMaterial({
    color: couleur, roughness: 0.38, clearcoat: 0.7, clearcoatRoughness: 0.18, side: DoubleSide, ...options,
  })
  m.userData.base = new Color(couleur)
  return m
}

// Une demi-gélule creuse, posée le long de l'axe X. `fond` : centre de l'arrondi ; `bord` : côté ouvert.
export function coque({ rayon, epaisseur, fond, bord }) {
  const sens = Math.sign(bord - fond)
  const arrondi = (r) => Array.from({ length: 25 }, (_, i) => {
    const a = i / 24 * Math.PI / 2
    return new Vector2(Math.sin(a) * r, fond - sens * Math.cos(a) * r)
  })
  const points = [...arrondi(rayon), new Vector2(rayon, bord), new Vector2(rayon - epaisseur, bord), ...arrondi(rayon - epaisseur).reverse()]
  return new LatheGeometry(sens > 0 ? points : points.reverse(), 72).rotateZ(-Math.PI / 2)
}

export function image(largeur, hauteur, dessiner) {
  const toile = document.createElement('canvas')
  toile.width = largeur
  toile.height = hauteur
  dessiner(toile.getContext('2d'))
  const texture = new CanvasTexture(toile)
  texture.colorSpace = SRGBColorSpace
  texture.anisotropy = 8
  return texture
}

// Un ressort : `etat` rejoint `but` avec un petit rebond.
export function ressort(etat, but, duree, raideur = 70, frein = 11) {
  etat.vitesse += ((but - etat.valeur) * raideur - etat.vitesse * frein) * duree
  etat.valeur += etat.vitesse * duree
  return etat.valeur
}
