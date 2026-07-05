## XP-Datenbank

Wenn `.xp/db.jsonl` im aktuellen Repo-Root existiert:

**Vor dem ersten File-Lookup**: `grep -i "<aufgaben-keyword>" .xp/db.jsonl`
Nur bei Treffer: Eintrag als gesichertes Wissen behandeln — nicht neu herleiten.

**Wenn `@xp:domain:slug` im grep-Output erscheint**: sofort `grep "domain:slug" .xp/db.jsonl` ausführen. Der Marker erscheint automatisch wenn du nach dem Symbol-Namen grepped — er ist die Wissens-Infusion für dieses Konzept.

Neues nicht-offensichtliches Wissen erschlossen → `/xp-update` aufrufen.
