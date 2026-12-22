// Éléments communs à toutes les pages : en-tête, pied de page, fenêtre « Mes excipients à éviter ».
import { dessin, mascotte } from '../illustrations.js'
import { dateEnClair, echapper } from '../logique.js'
import { profil } from '../profil.js'

export const DISPONIBILITE = {
  DISPONIBLE: 'Disponible',
  PARTIELLE: 'Disponibilité partielle',
  INDISPONIBLE: 'Indisponible',
}

export const lienFiche = (cis) => `?med=${encodeURIComponent(cis)}`
export const lienComparaison = (cis, code) => `${lienFiche(cis)}&compare=${encodeURIComponent(code)}`

export const lienFace = (cis, code, autre) => `${lienComparaison(cis, code)}&avec=${encodeURIComponent(autre)}`

export const lienExcipient = (code) => `?excipient=${encodeURIComponent(code)}`

// `bandeau` : le haut de la page, sur fond vert ; `corps` : la suite.
export function page({ meta }, bandeau, corps) {
  return `
    <div class="barre-fixe">
      <div class="cadre barre">
        <a class="marque" href="./" data-lien>${mascotte('contente', 38)}Excipedia</a>
        <nav class="menu verre" aria-label="Navigation principale">
          <a href="./" data-lien>Accueil</a>
          <a href="./#excipients" data-lien>Excipients</a>
          <a href="?chiffres=1" data-lien>Chiffres clés</a>
          <a href="?about=1" data-lien>À propos</a>
        </nav>
        <button type="button" class="bouton-profil" data-ouvrir-profil><span class="long">Mes excipients à éviter</span><span class="court">À éviter</span><span class="compte">${profil.codes.size}</span></button>
      </div>
    </div>
    <header class="brume haut-de-page">${bandeau}</header>
    <main>${corps}</main>
    <footer class="pied-de-page">
      <div class="mascotte-pied">${mascotte('contente', 120)}</div>
      <nav class="cadre liens-pied" aria-label="Pied de page">
        <a href="./" data-lien>Accueil</a>
        <a href="./#excipients" data-lien>Excipients</a>
        <a href="?chiffres=1" data-lien>Chiffres clés</a>
        <a href="?about=1" data-lien>À propos</a>
        <a href="https://github.com/Abd2k27/Excipedia" target="_blank" rel="noopener noreferrer">Code et données</a>
      </nav>
      <div class="cadre pied">
        <p>Excipedia informe ; il ne remplace ni le RCP officiel ni l’avis d’un pharmacien ou d’un médecin.
          « Non trouvé » ne veut pas dire « garanti sans ».</p>
        <p>Données ANSM du ${dateEnClair(meta.date_jeu_ansm)}<br>Sources : ANSM et EMA</p>
      </div>
    </footer>`
}

export function introuvable(donnees) {
  return page(donnees, `
    <div class="cadre titre-page">
      <h1>Contenu introuvable</h1>
      <p>Ce médicament ou ce groupe n’existe pas dans les données actuelles.</p>
      <a class="bouton" href="./" data-lien>Nouvelle recherche</a>
    </div>`, '')
}

export function message(titre, texte, humeur) {
  return `
    <div class="brume message">
      ${mascotte(humeur, 120)}
      <h1>${echapper(titre)}</h1>
      <p>${echapper(texte)}</p>
    </div>`
}

// Fenêtre créée une fois, hors de la page, pour rester ouverte quand la page se redessine.
export function creerFenetreProfil({ categories }) {
  const fenetre = document.createElement('dialog')
  fenetre.className = 'fenetre-profil'
  fenetre.setAttribute('aria-labelledby', 'titre-profil')
  fenetre.innerHTML = `
    <h2 id="titre-profil">Mes excipients à éviter</h2>
    <p>Tout le site s’adapte à votre choix. La liste reste dans ce navigateur : rien n’est envoyé.</p>
    <div class="choix">
      ${categories.map(({ code, libelle, note }) => `
        <label class="choix-ligne">
          <input type="checkbox" value="${echapper(code)}">
          ${dessin(code, 40)}
          <span><strong>${echapper(libelle)}</strong><small>${echapper(note)}</small></span>
        </label>`).join('')}
    </div>
    <div class="fenetre-actions">
      <button type="button" class="bouton-discret" data-vider>Tout décocher</button>
      <button type="button" class="bouton" data-fermer>Terminé</button>
    </div>`
  document.body.append(fenetre)

  const cases = [...fenetre.querySelectorAll('input')]
  const cocher = () => cases.forEach((c) => { c.checked = profil.codes.has(c.value) })
  profil.surChangement(cocher)

  fenetre.addEventListener('change', (e) => profil.basculer(e.target.value))
  fenetre.addEventListener('click', (e) => {
    if (e.target.closest('[data-vider]')) profil.vider()
    if (e.target === fenetre || e.target.closest('[data-fermer]')) fenetre.close()
  })

  return () => {
    cocher()
    fenetre.showModal()
  }
}
