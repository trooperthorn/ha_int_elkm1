## 📝 Automation Blueprints
Click below to instantly import curated Elk-M1 security automations into your Home Assistant instance.

Codes: every Elk-M1 disarm and bypass needs a 4 to 6 digit code in the action. A blueprint
that arms without a code (Good Night Perimeter Guard, presence arming) needs the
integration's opt-in **Arm with the stored PIN when no code is entered** option.

### Pre-Arm Status Validation
Checks for open zones before allowing the system to arm, routing a warning to your media players if a door or window is open.
[![Open your Home Assistant instance and show the blueprint import dialog.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https://github.com/trooperthorn/ha_int_elkm1/blob/main/blueprints/pre_arm_validation.yaml)

### Elk Voice Event Mirroring
Captures Elk-M1 physical voice announcements (ASCII `sw`/`dm` payloads) and rebroadcasts them across your smart speaker ecosystem.
[![Open your Home Assistant instance and show the blueprint import dialog.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https://github.com/trooperthorn/ha_int_elkm1/blob/main/blueprints/voice_mirror.yaml)
