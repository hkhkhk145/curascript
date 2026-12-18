# Plotter Pen für Cura 5.11 und 5.14

Post-Processing-Skript für Cura 5.11 und 5.14, wenn der Drucker als Plotter mit einem Stift statt eines Extruders verwendet wird.

## Verhalten

- Entfernt Temperatur- und Temperaturwartebefehle: `M104`, `M105`, `M109`, `M116`, `M140`, `M141`, `M155`, `M190` und `M191`.
- Entfernt standardmäßig Bewegung vor dem ersten Layer sowie die kompletten `SKIRT`- und `BRIM`-Abschnitte, damit keine Prime Line, kein Skirt und kein Brim gezeichnet werden.
- Ersetzt `G28` durch:
  1. Stift auf Safe Z fahren.
  2. `G28 X Y`.
  3. Nach `X0 Y0` fahren.
  4. `G28 Z`.
  5. Wieder auf Safe Z fahren und danach bei einem mitten im Druck ausgeführten Homing zur letzten XY-Position zurückkehren.
- Fährt vor jeder XY-Bewegung mit abgesenktem Stift zunächst auf Safe Z.
- Senkt den Stift erst ab, nachdem die Ziel-XY-Position erreicht wurde und der nächste Move tatsächlich zeichnet.
- Hebt den Stift nach dem letzten zeichnenden Move beziehungsweise vor Homing, Pausieren oder anderen Bewegungsbefehlen wieder auf Safe Z an.
- Verwirft ein Z-Absenken unter die Schreibhöhe während eines Travels und holt es erst vor dem nächsten zeichnenden Move nach.

Standardwerte:

- Safe Z: `2 mm`
- Stift unten unterhalb von: `1 mm`
- Fallback-Schreib-Z für den ersten Pfad: `0.2 mm`

## Installation in Cura 5.11 und 5.14

1. `PlotterPen.py` in den benutzerdefinierten Post-Processing-Skriptordner der verwendeten Cura-Version kopieren.
2. Unter Linux beispielsweise für Cura 5.11:

   ```text
   ~/.local/share/cura/5.11/plugins/PostProcessingPlugin/scripts/PlotterPen.py
   ```

   Für Cura 5.14 ersetze `5.11` durch `5.14` im Pfad.

3. Cura neu starten.
4. In Cura unter **Extensions → Post Processing → Modify G-Code** das Skript **Plotter Pen** hinzufügen.
5. Safe Z und Schreibhöhe an den Plotter anpassen und eine Testdatei ohne Stift beziehungsweise mit sicherem Not-Aus testen.

Das Skript ist für den Cura-Standard-G-code mit absoluten XYZ-Bewegungen (`G90`) ausgelegt. Vor produktiver Nutzung sollte der Stift angehoben und der erzeugte G-code kontrolliert werden.

## Tests

Die Tests benötigen kein Cura und verwenden einen kleinen Stub für die Cura-Script-Basisklasse:

```bash
python3 -m unittest discover -s tests -v
```
