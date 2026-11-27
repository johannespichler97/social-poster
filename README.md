# Social Poster

Ein Claude-Code-Plugin, mit dem jeder im Team fertige **Market-Analytics**-Videos auf **TikTok, YouTube Shorts, Instagram Reels und Facebook**
posten kann. Gepostet wird über unseren gemeinsamen Postiz-Account.

- Du sagst deinem Claude einfach: **„Das Video ist fertig, poste es.“**
- Claude schreibt die Captions selbst, im Market-Analytics-Stil (`brand.md`).
- Postiz plant das Video im **nächsten freien Slot** ein, auf allen Plattformen zur gleichen Zeit.
- Hochgeladen heißt freigegeben. Vorher wird nichts nachgefragt.

## Installation (einmal pro Person)

Sag deinem Claude in der Claude-Desktop-App (Code-Tab):

> Installiere das Plugin social-poster von github.com/johannespichler97/social-poster

Claude führt dafür diese zwei Befehle aus:

```bash
claude plugin marketplace add johannespichler97/social-poster
```

```bash
claude plugin install social-poster@social-poster
```

Starte danach eine neue Session und sag **„Richte den Social Poster ein.“** Claude fragt dann zwei Dinge ab:

1. **Postiz-API-Key:** Claude öffnet eine Datei, in die du den Key einfügst. Den Key bekommst du vom Admin. Er
   liegt danach nur auf deinem Rechner (`~/.config/social-poster/`) und gehört nie in den Chat.
2. **Video-Ordner:** Claude fragt im Chat, aus welchem Ordner er deine fertigen Videos nehmen soll.

Danach reicht **„Poste das neue Video.“** Claude nimmt die Videos aus deinem Ordner, die noch nicht gepostet
wurden. Ein Video, das nie raus soll, kannst du mit „Das Video nicht posten“ ausblenden.

## Updates

> Aktualisiere das Plugin social-poster

Claude führt dann diese zwei Befehle aus und startet danach eine neue Session:

```bash
claude plugin marketplace update social-poster
```

```bash
claude plugin update social-poster@social-poster
```

## Für den Admin (in Postiz)

- **Posting-Zeiten:** Kalender → beim jeweiligen Kanal „…“ → **Edit Time Slots**. Stell bei allen vier Kanälen
  die gleichen Zeiten ein, und mach das in einem Browser mit österreichischer Zeitzone.
- **API-Key:** Settings → Developers. Es gibt einen Key für den ganzen Workspace. Verlässt jemand das Team, erzeugst
  du einen neuen Key und gibst ihn allen anderen.
- **Caption-Stil ändern:** Bearbeite `brand.md` und committe die Änderung. Danach aktualisieren alle das Plugin.
