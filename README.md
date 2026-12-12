<div align="center">

<img src="https://raw.githubusercontent.com/Flowingblood/surplife_led/main/custom_components/surplife_led/brand/icon@2x.png" alt="Surplife LED Keyframes" width="140">

# Surplife LED Keyframes

**Eigene Lichtanimationen für Surplife-Bluetooth-Lichterketten, direkt in Home Assistant.**<br>
Jedes Segment, jeder Keyframe, jede Farbe. Lokal, ohne Cloud und ohne App.

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5?style=for-the-badge&logo=homeassistantcommunitystore&logoColor=white)](https://hacs.xyz)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.11%2B-18BCF2?style=for-the-badge&logo=homeassistant&logoColor=white)](https://www.home-assistant.io)
[![Bluetooth LE](https://img.shields.io/badge/Bluetooth-LE-0082FC?style=for-the-badge&logo=bluetooth&logoColor=white)](#-voraussetzungen)
[![Version](https://img.shields.io/badge/Version-1.0.14-FF8A00?style=for-the-badge)](https://github.com/Flowingblood/surplife_led/releases)
[![100 % lokal](https://img.shields.io/badge/100%25-lokal-2EA043?style=for-the-badge)](#-technische-details)

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Flowingblood&repository=surplife_led&category=integration)
[![Integration einrichten](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=surplife_led)

</div>

<p align="center">
  <img src="https://raw.githubusercontent.com/Flowingblood/surplife_led/main/docs/editor.png" alt="Der Keyframe-Editor in Home Assistant" width="900">
</p>

---

## ✨ Funktionen

| | |
|---|---|
| 🎨 **Keyframe-Editor** | Eigene Seite in der Seitenleiste. Jedes Segment jedes Keyframes einzeln einfärben, per Klick oder durch Ziehen. |
| 🌈 **Animationen als Effekte** | Gespeicherte Animationen erscheinen sofort in der Effektliste des Lichts, nutzbar in Dashboards, Szenen und Automationen. |
| 💡 **Vollwertiges Licht** | Ein/Aus, Farbe und Helligkeit. Die Helligkeit dimmt auch laufende Animationen. |
| 🔁 **Lauflichter in Sekunden** | Keyframe duplizieren, mit **Schieben ▶** um ein Segment versetzen, wiederholen. Fertig ist das Lauflicht. |
| 👀 **Vorschau** | Den aktuellen Stand direkt auf der Kette ansehen, ohne zu speichern. |
| 📏 **Variable Länge** | Segmentanzahl pro Kette einstellbar (Standard 50). |
| 🔒 **100 % lokal** | Bluetooth direkt aus Home Assistant, auch über ESPHome-Bluetooth-Proxys. Keine Cloud, kein Konto. |
| 🧠 **Echter Zustand** | Ein/Aus wird von der Kette zurückgemeldet. Farbe, Helligkeit und Effekt überstehen Neustarts. |

---

## 📋 Voraussetzungen

- **Home Assistant 2024.11** oder neuer
- **Bluetooth in Home Assistant**: ein Bluetooth-Adapter am HA-Rechner oder ein [ESPHome-Bluetooth-Proxy](https://esphome.io/components/bluetooth_proxy.html) in Reichweite der Kette
- Eine **Surplife-Lichterkette**, die sich per Bluetooth als `IOTBT…` meldet

> [!IMPORTANT]
> Die Kette erlaubt nur **eine** Bluetooth-Verbindung. Schließe die Surplife-App, solange Home Assistant die Kette steuert.

---

## 📦 Installation

### Über HACS (empfohlen)

1. Klicke auf **In HACS öffnen** oben, oder öffne in HACS **⋮ → Benutzerdefinierte Repositories** und füge
   `https://github.com/Flowingblood/surplife_led` mit dem Typ **Integration** hinzu.
2. Suche **Surplife LED Keyframes** und klicke auf **Herunterladen**.
3. Starte Home Assistant neu.

### Manuell

1. Lade dieses Repository herunter.
2. Kopiere den Ordner `custom_components/surplife_led` nach `/config/custom_components/`.
3. Starte Home Assistant neu.

---

## ⚙️ Einrichtung

1. Klicke auf **Integration einrichten** oben, oder öffne
   **Einstellungen → Geräte & Dienste → Integration hinzufügen → Surplife LED Keyframes**.
2. Wähle die gefundene Kette aus der Liste oder gib ihre **MAC-Adresse** ein (z. B. `08:65:F0:40:0C:9D`).
3. Gib die **Anzahl der Segmente** an, also wie viele Abschnitte der Kette eine eigene Farbe bekommen können.

Danach gibt es ein neues Licht, z. B. `light.iotbtc9d`, und in der Seitenleiste den Eintrag **Surplife LED**.
Die Segmentanzahl kannst du jederzeit unter **Konfigurieren** ändern.

Die Vorlage **Sanfte Weihnachtssterne** erscheint im Editor und als Lichteffekt.
Über einem konstant warm leuchtenden Grundton leuchten mehrere getrennte
Sternpunkte langsam bis zu neutralem Weiß auf und verblassen wieder. Farbe,
Geschwindigkeit und Keyframes lassen sich im Editor anpassen. Eine unveränderte
Standardvorlage wird beim Ändern der Segmentzahl
angepasst; eigene Bearbeitungen bleiben erhalten. Bei sehr langen Ketten stehen
weniger Keyframes und damit weniger Zwischenstufen zur Verfügung. Nach einem
Update die Vorlage erneut als Effekt starten, damit die Kette sie übernimmt.
Die Integration überträgt die Keyframes an die Kette; die tatsächliche Dauer
und Art der Übergänge werden von der Geräte-Firmware bestimmt und sind nicht
durch eine Software-Vorschau verifiziert.
Die Vorlage nutzt das gesamte vom Protokoll erlaubte Keyframe-Budget: Bei
50 Segmenten sind es 32 Keyframes (8.045 Bytes); ein 33. Keyframe überschreitet
das Dateilimit von 8.192 Bytes.

---

## 🎨 Der Keyframe-Editor

Eine Animation besteht aus mehreren **Keyframes**. Jeder Keyframe legt die Farbe jedes Segments fest, und die Kette spielt die Keyframes nacheinander in Schleife ab.

| Werkzeug | Funktion |
|---|---|
| **Pinsel** | Segment anklicken oder mit gedrückter Maustaste über mehrere Segmente ziehen |
| **Füllen** | Klick färbt den ganzen Keyframe |
| **Pipette** | Übernimmt die Farbe eines Segments |
| **Farbpalette** | Schnellfarben oder beliebige Farbe über das Farbfeld. **Aus** schaltet ein Segment ab. Dunklere Farben leuchten schwächer. |
| **Aktuelle Farbe** | Segmente mit diesem Eintrag übernehmen beim Start der Animation die aktuelle Lichtfarbe. Der dynamische Eintrag bleibt in den gespeicherten Keyframes erhalten. |
| **Keyframe-Nummer** | Wählt einen Keyframe aus. Dann gibt es **Schieben ◀ ▶**, **Nach vorne / hinten**, **Duplizieren** und **Löschen**. |
| **+ Keyframe** | Hängt eine Kopie des letzten Keyframes an |
| **↶ Rückgängig** | Macht die letzten Schritte rückgängig |

| Aktion | Was passiert |
|---|---|
| **▶ Vorschau an Kette** | Spielt den aktuellen Stand sofort ab, ohne zu speichern |
| **Speichern** | Speichert die Animation, sie steht sofort als Effekt bereit |
| **Als Effekt abspielen** | Speichert und startet die Animation über das Licht |

> [!TIP]
> **Lauflicht in 30 Sekunden:** Fülle den ersten Keyframe dunkelblau, male drei Segmente orange, dann
> **Duplizieren → Schieben ▶** so oft wiederholen, bis das Licht einmal durchgelaufen ist.

---

## 💡 Verwendung in Automationen

Animationen sind ganz normale Effekte des Lichts:

```yaml
automation:
  - alias: "Sonnenuntergang: Regenbogen"
    triggers:
      - trigger: sun
        event: sunset
    actions:
      - action: light.turn_on
        target:
          entity_id: light.iotbtc9d
        data:
          effect: Regenbogen
          brightness_pct: 60
```

Mit dem Effekt `off` kehrt die Kette zur festen Farbe zurück:

```yaml
action: light.turn_on
target:
  entity_id: light.iotbtc9d
data:
  effect: "off"
  rgb_color: [255, 120, 0]
```

---

## 🔧 Technische Details

<details>
<summary><b>Wie viele Keyframes passen auf die Kette?</b></summary>

<br>

Die Kette speichert eine Animation von höchstens **8192 Bytes**. Jeder Keyframe braucht `1 + 5 × Segmente` Bytes, dazu kommt ein Kopf von 13 Bytes.

| Segmente | max. Keyframes |
|---:|---:|
| 20 | 80 |
| 50 | **32** |
| 100 | 16 |

Der Editor zeigt das Limit an (z. B. `Keyframes: 10 / 32`) und verhindert zu große Animationen.

</details>

<details>
<summary><b>Wie spricht die Integration mit der Kette?</b></summary>

<br>

Das Protokoll wurde aus Mitschnitten der Surplife-App nachgebaut. Eine Animation wird als Datei in Blöcken zu 255 Bytes hochgeladen (`e0 30` / `e0 31` / `e0 1e`), und jeder Block wird von der Kette bestätigt. Farben werden als HSV übertragen. Eine feste Farbe ist eine Animation mit einem einzigen Keyframe.

Nach jedem Befehl bleibt die Verbindung 30 Sekunden offen, damit weitere Befehle schnell ausgeführt werden. Danach gibt die Integration die Kette wieder frei.

</details>

<details>
<summary><b>Wo werden die Animationen gespeichert?</b></summary>

<br>

Im Home-Assistant-Speicher (`.storage/surplife_led.animations`). Sie sind damit Teil jedes Home-Assistant-Backups.

</details>

---

## 🩺 Fehlersuche

| Problem | Lösung |
|---|---|
| *„Home Assistant sieht diese Kette nicht“* | Kette einschalten, Surplife-App schließen, Abstand zum Bluetooth-Adapter oder Proxy verkleinern |
| Licht ist *nicht verfügbar* | Die Kette ist außer Reichweite oder mit der App verbunden. Sobald sie wieder sichtbar ist, verbindet sich HA automatisch. |
| *Surplife LED* fehlt in der Seitenleiste | Seite mit **Strg + F5** neu laden. Der Editor ist nur für Administratoren sichtbar. |
| Animation wird abgelehnt | Zu viele Keyframes für die eingestellte Segmentanzahl, siehe [Technische Details](#-technische-details) |

Ausführliche Protokolle aktivierst du so in der `configuration.yaml`:

```yaml
logger:
  default: warning
  logs:
    custom_components.surplife_led: debug
```

Fehler und Ideen sind als [Issue](https://github.com/Flowingblood/surplife_led/issues) willkommen.

---

<div align="center">
<sub>Kein offizielles Produkt von Surplife. Entstanden durch Reverse Engineering der Bluetooth-Kommunikation.</sub>
</div>
