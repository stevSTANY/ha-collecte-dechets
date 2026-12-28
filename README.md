# Collecte des déchets pour Home Assistant

<img src="custom_components/collecte_dechets/brand/icon.png" width="96" alt="">

Affiche les prochains passages des poubelles à ton adresse, en France. Tu choisis ta ville et ta rue, le reste est trouvé tout seul.

**Projet personnel, non officiel. Il n'est ni fait, ni soutenu, ni approuvé par Publidata ou par les collectivités.**

## Est-ce que ma ville marche ?

Oui si ta collectivité publie ses collectes avec **Publidata**. Des calendriers ont été trouvés, par exemple, à Orléans, Tours, Lille, Nancy, Le Havre, Cherbourg, Châteauroux, Charleville-Mézières, Dunkerque ou Boulogne-Billancourt.

Rien trouvé à Paris, Lyon et Marseille. Quand il n'y a pas de calendrier, la page de configuration le dit.

## Installation

1. Copie le dossier `custom_components/collecte_dechets` dans le dossier `custom_components` de ta configuration Home Assistant.
2. Redémarre Home Assistant.
3. Va dans **Paramètres → Appareils et services → Ajouter une intégration**, cherche **Collecte des déchets**.
4. Entre ta ville ou ton code postal, puis ton adresse et ton type de logement.

Il faut Home Assistant 2026.3 ou plus récent. Pour changer d'adresse : menu de l'intégration → **Reconfigurer**.

## Ce que ça donne

| Entité | Contenu |
| --- | --- |
| À sortir | Les poubelles du prochain passage |
| Prochaine collecte | La date, avec les 10 suivantes en attributs |
| Jours avant la collecte | 0 = aujourd'hui |
| Une entité par type | Ordures ménagères, emballages, verre, déchets verts… |
| Collecte demain | Activé la veille : pratique pour une notification le soir |
| Collectes | Un calendrier |

Le calendrier est relu toutes les 12 heures : un changement ou un report publié par la collectivité est suivi tout seul. Si le service tombe en panne, le dernier calendrier lu sert encore 30 jours.

## Exemple de notification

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

## Vie privée

- Aucun compte n'est nécessaire.
- Le nom de la ville est envoyé à geo.api.gouv.fr (service public). L'adresse est envoyée à Publidata pour trouver le secteur, puis à chaque lecture.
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
