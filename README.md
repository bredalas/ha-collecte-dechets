# Collecte des déchets (Collect'iV) pour Home Assistant

Cette intégration affiche les jours de collecte de **votre adresse** dans Home Assistant, à partir du portail « Mes déchets » Collect'iV. C'est le portail du **SMICTOM d'Alsace Centrale**, et d'autres collectivités l'utilisent aussi.

- un **calendrier** Home Assistant de toutes les collectes ;
- un **capteur par bac** (bac gris, bac jaune…) qui donne la date du prochain passage ;
- un capteur **« Prochaine collecte »**, tous bacs confondus ;
- une alerte **« Poubelles à sortir »** qui s'allume la veille et reste allumée jusqu'à 10 h le jour même ;
- un **blueprint** pour être prévenu sur son téléphone.

Les reports dus aux jours fériés sont pris en compte, car les dates viennent directement du portail. Par exemple, la collecte du vendredi 1er janvier 2027 passe au samedi 2.

## Installation

**Avec HACS** : *HACS → ⋮ → Dépôts personnalisés*, ajoutez l'URL de ce dépôt (type *Intégration*), installez **Collecte des déchets**, puis redémarrez.

**À la main** : copiez `custom_components/collecte_dechets` dans le dossier `custom_components` de votre configuration, puis redémarrez.

Ensuite : *Paramètres → Appareils et services → Ajouter une intégration → Collecte des déchets*.
1. Gardez le portail proposé si vous dépendez du SMICTOM d'Alsace Centrale. Sinon, mettez celui de votre collectivité (`mesdechets-….collect-iv.fr`).
2. Tapez le début du nom de votre commune.
3. Tapez votre numéro et votre rue.

Vous pouvez ajouter plusieurs adresses.

## Entités

| Entité | Contenu |
|---|---|
| `calendar.collecte_des_dechets` | toutes les collectes, sur un an |
| `sensor.collecte_des_dechets_bac_gris_omr` (un capteur par bac) | date du prochain passage ; attributs : `quand` (« demain », « mercredi (dans 3 jours) »…), `jours_restants`, `prochaines_dates`, `couleur` |
| `sensor.collecte_des_dechets_prochaine_collecte` | bac(s) du prochain passage ; attributs : `date`, `quand`, `bacs` |
| `binary_sensor.collecte_des_dechets_poubelles_a_sortir` | allumé la veille à partir de 12 h (réglable) et jusqu'à 10 h le jour de la collecte ; attribut `message` prêt à envoyer |

Le jour de la collecte, passé 10 h, les capteurs affichent le passage suivant.

**Mise à jour** : l'intégration récupère l'année à venir **toutes les 6 heures**. Les changements de dernière minute et les nouveaux calendriers annuels apparaissent donc tout seuls. Si le portail ne répond pas, le calendrier déjà connu est conservé. Les états (« demain », « à sortir ») sont recalculés à chaque heure.

## Notification la veille

Importez le blueprint : *Paramètres → Automatisations → Blueprints → Importer un blueprint*, avec l'adresse
`https://github.com/bredalas/ha-collecte-dechets/blob/main/blueprints/automation/collecte_dechets/rappel_poubelles.yaml`

Ensuite, créez une automatisation à partir de ce blueprint en choisissant votre téléphone. Vous recevrez par exemple : « Bac Gris (OMR) : collecte demain ».

L'heure de l'alerte se règle dans *Collecte des déchets → Configurer*.

## Exemple de carte

```yaml
type: vertical-stack
cards:
  - type: entities
    title: Poubelles
    entities:
      - entity: binary_sensor.collecte_des_dechets_poubelles_a_sortir
      - entity: sensor.collecte_des_dechets_bac_gris_omr
        secondary_info: none
      - entity: sensor.collecte_des_dechets_bac_jaune_tri
  - type: calendar
    entities:
      - calendar.collecte_des_dechets
    initial_view: listWeek
```

## Source des données

L'API publique du portail Collect'iV ne demande aucun compte :
- `/api/public/referentiel/communes?recherche=…`
- `/api/public/referentiel/adresses?codeInsee=…&recherche=…`
- `/api/public/calendrier?adresseId=…&dateDebut=…&dateFin=…`

## Tests

```bash
pip install pytest-homeassistant-custom-component
pytest
```
