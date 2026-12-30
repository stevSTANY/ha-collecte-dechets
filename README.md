# Collecte des déchets pour Home Assistant

**[English version](README.en.md)**

<img src="custom_components/collecte_dechets/brand/icon.png" width="96" alt="">

Affiche les prochains passages des poubelles à ton adresse, en France. Tu choisis ta ville et ta rue, le reste est trouvé tout seul.

**Projet personnel, non officiel. Il n'est ni fait, ni soutenu, ni approuvé par Publidata ou par les collectivités.**

Disponible dans le Marketplace officiel de Home Assistant :

[![Ouvrir dans le Marketplace de Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=stevSTANY&repository=ha-collecte-dechets&category=integration)
[![Ajouter l'intégration à Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=collecte_dechets)

## Est-ce que ma ville marche ?

Oui si ta collectivité publie ses collectes avec **Publidata**. Des calendriers ont été trouvés, par exemple, à Orléans, Tours, Lille, Nancy, Le Havre, Cherbourg, Châteauroux, Charleville-Mézières, Dunkerque ou Boulogne-Billancourt.

Rien trouvé à Paris, Lyon et Marseille. Quand il n'y a pas de calendrier, la page de configuration le dit.

## Installation

**Collecte des déchets** est disponible dans le Marketplace officiel de Home Assistant (anciennement HACS). Pas besoin d'ajouter un dépôt personnalisé.

1. Ouvre la page de l'intégration avec ce bouton, puis clique sur **Télécharger** :

   [![Ouvrir dans le Marketplace de Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=stevSTANY&repository=ha-collecte-dechets&category=integration)

   Sans le bouton : ouvre le Marketplace et cherche **Collecte des déchets**.
2. Redémarre Home Assistant.
3. Ajoute l'intégration avec ce bouton :

   [![Ajouter l'intégration à Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=collecte_dechets)

   Sans le bouton : **Paramètres → Appareils et services → Ajouter une intégration**, puis cherche **Collecte des déchets**.
4. Entre ta ville ou ton code postal, puis ton adresse et ton type de logement.

Installation à la main, sans le Marketplace : copie le dossier `custom_components/collecte_dechets` dans le dossier `custom_components` de ta configuration, redémarre, puis reprends à l'étape 3.

Il faut Home Assistant 2026.3 ou plus récent. Pour changer d'adresse : menu de l'intégration → **Reconfigurer**.

## Ce que ça donne

**Collectes**

| Entité | Contenu |
| --- | --- |
| À sortir | Les poubelles du prochain passage |
| Prochaine collecte | La date, avec les suivantes en attributs |
| Jours avant la collecte | 0 = aujourd'hui |
| Collectes sur 7 jours, Dernière collecte | Pour suivre le rythme |
| Prochaine collecte annulée | Un passage supprimé, par exemple un jour férié |
| Une date par type | Ordures ménagères, emballages, verre, déchets verts… avec les consignes de tri en attributs |
| Jours avant, par type | Le nombre de jours pour chaque poubelle |
| Collecte aujourd'hui, Collecte demain | Pratique pour une notification |
| Collectes | Un calendrier |

**Alertes de la collectivité**

| Entité | Contenu |
| --- | --- |
| Alerte en cours, Nombre d'alertes, Dernière alerte | Reports, grèves, fermetures… avec le texte en attributs |
| Nouvelle alerte | Un événement, à chaque nouvelle alerte |

**Déchèteries et points de tri**

| Entité | Contenu |
| --- | --- |
| Déchèterie la plus proche | Nom, adresse et horaires |
| Distance, Ouverture et Fermeture de la déchèterie | La distance est à vol d'oiseau |
| Déchèterie ouverte | Selon les horaires publiés. Une fermeture annoncée seulement par une alerte n'est pas prise en compte |
| Un point de tri par type | Le plus proche : verre, papiers, textiles… |

S'ajoutent la collectivité et l'heure de la dernière lecture. Certaines entités manquent si la collectivité ne publie pas l'information.

Les collectes et les alertes sont relues toutes les 12 heures, les déchèteries et les points de tri une fois par semaine. Si le service tombe en panne, le dernier calendrier lu sert encore 30 jours.

Les capteurs de date ont aussi un attribut `quand`, à lire tel quel : « Aujourd'hui », « Demain » ou « Mercredi 6 janvier, dans 7 jours ». Pour l'afficher sur une tuile, choisis `quand` dans « Contenu de l'état » :

```yaml
type: tile
entity: sensor.poubelles_emballages
state_content: quand
```

## Exemples

Les noms des entités dépendent de ton installation : vérifie-les avant de copier.

La veille au soir :

```yaml
triggers:
  - trigger: time
    at: "19:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.poubelles_collecte_demain
    state: "on"
actions:
  - action: notify.notify
    data:
      message: "À sortir ce soir : {{ state_attr('binary_sensor.poubelles_collecte_demain', 'types') | join(', ') }}"
```

À chaque nouvelle alerte :

```yaml
triggers:
  - trigger: state
    entity_id: event.poubelles_nouvelle_alerte
    not_from: unavailable
actions:
  - action: notify.notify
    data:
      message: "{{ state_attr('event.poubelles_nouvelle_alerte', 'titre') }}"
```

## Vie privée

- Aucun compte n'est nécessaire.
- Le nom de la ville est envoyé à geo.api.gouv.fr (service public). L'adresse est envoyée à Publidata pour trouver le secteur ; ensuite, son numéro et sa position sont envoyés à chaque lecture. Les distances sont calculées chez toi.
- L'adresse est gardée seulement sur ton Home Assistant.

## Mentions légales

- Données : Publidata et la collectivité concernée ; communes : geo.api.gouv.fr. Elles restent à leurs auteurs et ne sont pas copiées dans ce dépôt.
- Le service de Publidata n'est pas documenté pour cet usage : il peut changer ou s'arrêter.
- « Publidata » est cité uniquement pour dire d'où viennent les données. Aucun logo n'est repris : l'icône a été dessinée pour ce projet.
- Les dates sont indicatives. En cas de doute, le calendrier officiel de la collectivité fait foi.
- Le fonctionnement du service a été compris grâce à [Waste Collection Schedule](https://github.com/mampfes/hacs_waste_collection_schedule) (licence MIT, Steffen Zimmermann). Le code d'ici a été écrit à part.
- Le code est sous licence MIT, sans garantie (voir [LICENSE](LICENSE)).

## Tests

```
python tests/run_schedule.py
pip install pytest-homeassistant-custom-component && pytest
```
