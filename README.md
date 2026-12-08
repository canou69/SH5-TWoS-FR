# Silent Hunter 5 – The Wolves of Steel 2.2.27 en français

Traduction française complète de **The Wolves of Steel (TWoS) 2.2.27** pour
Silent Hunter 5, sous forme de mods JSGME, avec le clavier **AZERTY**.

> **Statut : version bêta (0.9.0).** Les textes repris des packs de Choum ont été
> relus par leur auteur à l'époque. Les textes nouveaux ou modifiés depuis
> TWoS 2.2.12 ont été traduits par machine (Claude, Anthropic), **sans relecture
> par un francophone**. Signalez les erreurs dans les *Issues*.

## Contenu

| Mod JSGME | Contenu |
|---|---|
| `TWoS 2.2.27 FR` | Interface (`menu.txt`), campagnes et missions, messages radio mensuels, ordres du BdU, tutoriels et automatisations TDW, noms d'équipements, de compartiments et grades, descriptions des options TDW, clavier AZERTY (`Commands.cfg` et raccourcis TDW) |
| `TWoS  Real Navigation FR` | Textes et clavier AZERTY de l'add-on *TWoS  Real Navigation* |
| `TWoS  Encrypted BdU Orders FR` | Ordres chiffrés du BdU de l'add-on *TWoS  Encrypted BdU Orders* |
| `TWoS 2.2.27 FR - Documentation` | Changelog, manuels TDW, guides du Generic Patcher, readme des add-ons |

Ces mods **remplacent** les anciens packs français de TWoS 2.2.12 (`A.`, `B.`,
`C.`, `95- Clavier FR`) et les traductions séparées d'Open Horizons, IRAI, Lite
Campaign, FX_Update, Parts Magui, TDW NewUI, Reworked Morale, R.S.D et
Equipment upgrade, dont les textes sont intégrés à TWoS 2.2.27. Ces anciens
packs écrasaient aussi des fichiers de gameplay avec des valeurs périmées ; ce
n'est plus le cas ici : seuls les textes sont traduits, toutes les valeurs de
jeu sont celles de TWoS 2.2.27.

## Installation

Prérequis : Silent Hunter 5 (1.2.0) + **TWoS 2.2.27 Full** (+ Update 2.2.27).

1. Dans JSGME, désactivez tous les anciens mods de traduction française.
2. Téléchargez les zips de la dernière *Release* et décompressez-les dans le
   dossier `TWoS_Parts` du jeu (chaque zip contient un dossier de mod).
3. Activez dans cet ordre :
   1. vos add-ons TWoS habituels ;
   2. `TWoS 2.2.27 FR` ;
   3. `TWoS  Real Navigation FR`, **après** `TWoS  Real Navigation` (si utilisé) ;
   4. `TWoS  Encrypted BdU Orders FR`, **après** `TWoS  Encrypted BdU Orders`
      (si utilisé) ;
   5. `TWoS 2.2.27 FR - Documentation` (facultatif).

**Attention à l'ordre.** JSGME laisse le dernier mod activé écraser les
précédents. Si `TWoS 2.2.27 FR` est activé **après** les deux autres mods FR,
il remplace :
- le `menu.txt` et le `Commands.cfg` de `TWoS  Real Navigation FR` (textes et
  raccourcis de Real Navigation perdus) ;
- les ordres du BdU chiffrés de `TWoS  Encrypted BdU Orders FR` (355 fichiers
  remplacés par les ordres en clair).

Pour corriger, désactivez dans JSGME les mods FR, puis réactivez-les dans
l'ordre ci-dessus. Si vous utilisez `TWoS  Real Navigation`, activez aussi
`TWoS  Real Navigation FR` : sans lui, `TWoS 2.2.27 FR` remplace le `menu.txt`
et le `Commands.cfg` de Real Navigation.

N'activez pas d'ancien mod français écrit pour une version antérieure de TWoS
(par exemple *Wolfes From The Deep v.1.0.3 FRA*) après ce pack : il remplace
des centaines de ses fichiers (`menu.txt`, messages radio, campagnes, ordres du
BdU) par des textes et des données périmés.

Un mod de gameplay qui modifie les mêmes fichiers `.upc`/`.upcge` doit être
activé **après** `TWoS 2.2.27 FR` ; ses propres textes remplaceront alors la
traduction de ces fichiers.

## Points connus

- **Clavier** : A↔Q et W↔Z sont échangés partout, comme sur un clavier AZERTY.
  Le journal de bord TDW s'ouvre avec **A**.
- **Titre du journal « U-\*\* »** : c'est un réglage de TWoS, pas de la
  traduction. Réglez le numéro de votre U-boot dans l'OptionsFileEditorViewer,
  catégorie *Ships Journal* (il est indiqué par `UnitName=` dans
  `Documents\SH5\data\cfg\playersettings.cfg`). À refaire après un changement de
  sous-marin : ni TWoS ni le jeu ne le mettent à jour.
- **Options TDW** : le mod contient `TheDarkWraithUserOptions.py`. Le désactiver
  puis le réactiver dans JSGME remet vos réglages d'options aux valeurs du mod.
- `Equipment.upc`, `Weapons.upc` et `Qualifications.upc` restent en anglais,
  comme dans le jeu original français.
- Restent en anglais par choix : noms propres, chiffrement Enigma, identifiants
  lus par le jeu.

## Reconstruire les mods

Les mods sont générés à partir des fichiers anglais de TWoS 2.2.27 et des
traductions de ce dépôt, sans rien télécharger :

```sh
TWOS=/chemin/TWoS_2.2.27 OLDFR=/chemin/anciens_mods_FR BK=/chemin/!BACKUP sh build.sh
python tools/test_sh5_fr_pack.py   # tests sur données synthétiques
```

- `tools/sh5_fr_pack.py` : générateur. Il reprend une traduction de Choum
  uniquement si le texte anglais n'a pas changé depuis 2.2.12 et si les nombres
  et les dates concordent.
- `translations/manual/*.tsv` : traductions ajoutées (chemin, identifiant,
  texte ; `*` = ce texte anglais partout). Elles priment sur le reste.
- `translations/docs/` : documentation traduite.

## Crédits et autorisations

Voir [CREDITS.md](CREDITS.md). Silent Hunter 5 est une marque d'Ubisoft. Ce
dépôt ne contient aucun fichier du jeu de base ; les zips des *Releases*
contiennent des fichiers de TWoS dont seul le texte a été traduit.
