// Textes des pages d'excipient, repris des notes du pipeline (table `categories`) et séparés en deux :
// pourquoi on le suit, et ce qu'il ne faut pas confondre. Une catégorie absente d'ici affiche sa note.
// `racines` : ce qui, dans un nom ou sa précision, désigne l'excipient (voir `nomsFrequents`).
export const TEXTES = {
  lactose: {
    racines: ['lactose'],
    pourquoi: 'Il est suivi pour l’intolérance au lactose et la galactosémie.',
    piege: 'Il peut se cacher dans un mélange au nom commercial, comme Cellactose ou Opadry.',
  },
  gelatine: {
    racines: ['gelatine'],
    pourquoi: 'Elle est d’origine animale : porc, bœuf ou poisson. Le RCP ne précise presque jamais laquelle, et Excipedia ne la devine pas.',
    piege: 'L’« amidon prégélatinisé » n’a rien à voir avec la gélatine.',
  },
  ethanol: {
    racines: ['ethanol', 'alcool', 'ethylique'],
    pourquoi: 'Seul l’alcool éthylique compte ici. Les alcoolats et alcoolatures (extraits d’arôme) en contiennent, comme les alcools dénaturés.',
    piege: 'Beaucoup d’« alcools » n’en sont pas : alcool polyvinylique, benzylique, cétylique, isopropylique, méthanol…',
  },
  aspartame: {
    racines: ['aspartam'],
    pourquoi: 'C’est une source de phénylalanine, à éviter en cas de phénylcétonurie.',
    piege: 'Il s’écrit le plus souvent « aspartam », sans « e ».',
  },
  arachide: {
    racines: ['arachide'],
    pourquoi: 'Il est suivi pour l’allergie à l’arachide.',
    piege: 'Un risque croisé avec le soja est possible.',
  },
  soja: {
    racines: ['soja'],
    pourquoi: 'Il est suivi pour l’allergie au soja. Il est souvent dans une encre, un pelliculage ou une huile.',
    piege: 'La « lécithine » sans origine indiquée n’est pas classée : Excipedia ne devine pas.',
  },
  ble: {
    racines: ['ble', 'gluten'],
    pourquoi: 'Il est suivi pour la maladie cœliaque : l’amidon de blé peut contenir du gluten.',
    piege: 'Le « blé noir » (sarrasin) n’est pas du blé.',
  },
  saccharose: {
    racines: ['saccharose', 'sucre'],
    pourquoi: 'Il est suivi pour l’intolérance au fructose et le diabète. Les sphères de sucre en contiennent.',
    piege: 'Les esters de saccharose (stéarate, palmitate) et le sucralose n’en sont pas.',
  },
  sorbitol: {
    racines: ['sorbitol'],
    pourquoi: 'Il est suivi pour l’intolérance au fructose.',
    piege: 'Les « anhydrides de sorbitol » (sorbitan) n’en sont pas.',
  },
  parabenes: {
    racines: ['parahydroxybenzoate', 'hydroxybenzoate', 'parabene'],
    pourquoi: 'Ce sont des conservateurs ; des réactions allergiques sont possibles.',
    piege: 'Les RCP écrivent rarement « parabène », mais « parahydroxybenzoate ».',
  },
  colorants_azoiques: {
    racines: [],
    pourquoi: 'Des réactions allergiques sont possibles. Seuls les colorants azoïques comptent.',
    piege: 'Le jaune de quinoléine (E104) et l’indigotine (E132) n’en sont pas.',
  },
  dioxyde_de_titane: {
    racines: ['titane'],
    pourquoi: 'Ce colorant blanc est interdit dans les aliments en Europe depuis 2022, mais encore autorisé dans les médicaments.',
    piege: 'Dans une composition, il est presque toujours suivi de son numéro : E171.',
  },
}
