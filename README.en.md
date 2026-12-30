# Collecte des déchets (waste collection) for Home Assistant

**[Version française](README.md)**

<img src="custom_components/collecte_dechets/brand/icon.png" width="96" alt="">

Shows the next waste collections at your address, in France. You choose your town and street, and the rest is found for you.

**Personal, unofficial project. It is not made, supported or approved by Publidata or by any local authority.**

Available in the official Home Assistant Marketplace:

[![Open in the Home Assistant Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=stevSTANY&repository=ha-collecte-dechets&category=integration)
[![Add the integration to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=collecte_dechets)

## Does it work in my town?

Yes, if your local authority publishes its collections with **Publidata**. Schedules were found, for example, in Orléans, Tours, Lille, Nancy, Le Havre, Cherbourg, Châteauroux, Charleville-Mézières, Dunkirk and Boulogne-Billancourt.

Nothing was found in Paris, Lyon or Marseille. When there is no schedule, the setup page says so.

## Installation

**Collecte des déchets** is available in the official Home Assistant Marketplace (formerly HACS). You don't need to add a custom repository.

1. Open the integration's page with this button, then click **Download**:

   [![Open in the Home Assistant Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=stevSTANY&repository=ha-collecte-dechets&category=integration)

   Without the button: open the Marketplace and search for **Collecte des déchets**.
2. Restart Home Assistant.
3. Add the integration with this button:

   [![Add the integration to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=collecte_dechets)

   Without the button: **Settings → Devices & services → Add integration**, then search for **Collecte des déchets**.
4. Enter your town or postcode, then your address and type of housing.

To install by hand, without the Marketplace: copy the `custom_components/collecte_dechets` folder into the `custom_components` folder of your configuration, restart, then continue from step 3.

Home Assistant 2026.3 or later is required. To change the address: integration menu → **Reconfigure**.

## What you get

**Collections**

| Entity | Content |
| --- | --- |
| To put out | The bins of the next collection |
| Next collection | The date, with the following ones as attributes |
| Days until collection | 0 = today |
| Collections in 7 days, Last collection | To follow the rhythm |
| Next cancelled collection | A collection that will not take place, on a public holiday for example |
| One date per type | Household waste, packaging, glass, garden waste… with the sorting rules as attributes |
| Days until, per type | The number of days for each bin |
| Collection today, Collection tomorrow | Handy for a notification |
| Collections | A calendar |

**Alerts from the local authority**

| Entity | Content |
| --- | --- |
| Alert in progress, Number of alerts, Latest alert | Postponements, strikes, closures… with the text as an attribute |
| New alert | An event, for each new alert |

**Recycling centres and drop-off points**

| Entity | Content |
| --- | --- |
| Nearest recycling centre | Name, address and opening hours |
| Recycling centre distance, opens and closes | The distance is as the crow flies |
| Recycling centre open | Based on the published hours. A closure announced only in an alert is not taken into account |
| One drop-off point per type | The nearest one: glass, paper, textiles… |

There are also entities for the local authority and the time of the last read. Some entities are missing when the local authority does not publish the information. Attribute names, waste types and texts from the local authority are in French.

Collections and alerts are read every 12 hours, recycling centres and drop-off points once a week. If the service goes down, the last schedule read is used for up to 30 days.

Date sensors also have a `quand` attribute, ready to read, in French: "Aujourd'hui", "Demain" or "Mercredi 6 janvier, dans 7 jours". To show it on a tile, choose `quand` in "State content":

```yaml
type: tile
entity: sensor.poubelles_emballages
state_content: quand
```

## Examples

Entity names depend on your installation: check them before copying.

The evening before:

```yaml
triggers:
  - trigger: time
    at: "19:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.poubelles_collection_tomorrow
    state: "on"
actions:
  - action: notify.notify
    data:
      message: "To put out tonight: {{ state_attr('binary_sensor.poubelles_collection_tomorrow', 'types') | join(', ') }}"
```

For each new alert:

```yaml
triggers:
  - trigger: state
    entity_id: event.poubelles_new_alert
    not_from: unavailable
actions:
  - action: notify.notify
    data:
      message: "{{ state_attr('event.poubelles_new_alert', 'titre') }}"
```

## Privacy

- No account is needed.
- The town name is sent to geo.api.gouv.fr (French public service). The address is sent to Publidata to find the area; after that, its identifier and position are sent at each read. Distances are calculated on your side.
- The address is stored only in your Home Assistant.

## Legal notice

- Data: Publidata and the local authority concerned; towns: geo.api.gouv.fr. It remains the property of its authors and is not copied into this repository.
- The Publidata service is not documented for this use: it may change or stop.
- "Publidata" is mentioned only to say where the data comes from. No logo is reused: the icon was drawn for this project.
- Dates are for information only. If in doubt, the official calendar of your local authority prevails.
- [Waste Collection Schedule](https://github.com/mampfes/hacs_waste_collection_schedule) (MIT licence, Steffen Zimmermann) helped to understand how the service works. The code here was written separately.
- The code is under the MIT licence, without warranty (see [LICENSE](LICENSE)).

## Tests

```
python tests/run_schedule.py
pip install pytest-homeassistant-custom-component && pytest
```
