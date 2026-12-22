import { dateEnClair } from '../logique.js'
import { page } from './gabarit.js'

export function vueAPropos(donnees) {
  return page(donnees, `
    <div class="cadre titre-page">
      <h1>Comment fonctionne Excipedia ?</h1>
      <p class="chapeau">Excipedia transforme des données pharmaceutiques officielles en informations plus faciles à consulter et à comparer.</p>
    </div>`, `
    <section class="cadre bloc texte">
      <h2>Le principe</h2>
      <p>Deux médicaments d’un même groupe générique contiennent la même substance active, mais leurs excipients
        peuvent différer. Excipedia montre ces différences.</p>
      <h2>Comment les excipients sont-ils trouvés ?</h2>
      <ol>
        <li>Le RCP officiel du médicament est récupéré.</li>
        <li>La section 6.1 « Liste des excipients » est lue, puis découpée excipient par excipient.</li>
        <li>Chaque excipient est rattaché, s’il y a lieu, à l’une des ${donnees.categories.length} catégories suivies.</li>
        <li>Le résultat est comparé aux excipients à effet notoire déclarés par l’ANSM.</li>
        <li>Les médicaments d’un même groupe générique sont comparés entre eux.</li>
      </ol>
      <h2>Que veut dire « non trouvé » ?</h2>
      <p>L’excipient n’a pas été trouvé dans les documents officiels lus. Ce n’est jamais une garantie d’absence.
        En cas d’allergie, d’intolérance ou de doute, le RCP officiel et l’avis d’un professionnel de santé restent
        les références.</p>
      <h2>D’où viennent les données ?</h2>
      <p>La majorité vient du jeu ANSM Open Data du ${dateEnClair(donnees.meta.date_jeu_ansm)}. Pour certains
        médicaments autorisés au niveau européen, Excipedia lit les RCP français publiés par l’EMA. Ni l’ANSM ni
        l’EMA n’approuvent Excipedia. Le code et les données sont ouverts, sur
        <a href="https://github.com/Abd2k27/Excipedia" target="_blank" rel="noopener noreferrer">GitHub</a>.</p>
      <h2>Que devient ma liste d’excipients ?</h2>
      <p>Elle est enregistrée dans votre navigateur et n’en sort pas.</p>
    </section>`)
}
