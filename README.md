# Bitcoin Live Signals

[![CI](https://github.com/sandroabashishvili/Bitcoin-Live-Signals/actions/workflows/ci.yml/badge.svg)](https://github.com/sandroabashishvili/Bitcoin-Live-Signals/actions/workflows/ci.yml)

![Bitcoin Live Signals](platform_v2/public_site/assets/site-social-og.png)

Bitcoin Live Signals ist ein langfristiges Entwicklungsprojekt für nachvollziehbare
Bitcoin-Signale, Marktkontext und simulierte Strategieauswertung. Die Plattform
trennt Spot-, Futures- und Hedge-Simulationen und macht Signale, blockierte
Einstiege, TP-/SL-Strukturen, Positionen und Ergebnisse sichtbar.

*(Hinweis zur Namenshistorie: Der interne Entwicklungs-Codename und lokale Ordnername lautet `SmartSignalHub`; die einheitliche öffentliche Marke ist **Bitcoin Live Signals**.)*

**Live:** [livetradingsignals.de](https://livetradingsignals.de/)

## Architektur

```mermaid
flowchart LR
    A["Binance Market Data<br/>Spot · Futures · Orderbook"] --> B["Python Services (platform_v2)<br/>Signal-Logik · Scoring · Risk Gates"]
    B --> C["Simulations-Engines<br/>Spot · Futures · Hedge"]
    B --> D["News & Telegram Layer<br/>Curated Crypto News · Bot Alerts"]
    C --> E["Static Dashboard Publisher<br/>HTML · ECharts · Sitemap & SEO"]
    D --> E
    E --> F["Hetzner VPS (Caddy HTTPS)<br/>livetradingsignals.de"]
```

## Projekt und Veröffentlichung

Der Entwicklungsordner enthält den öffentlichen Quellcode von `Bitcoin-Live-Signals` auf `main`
(Python-Code, Generatoren, Tests, Dokumentation und statische Ressourcen).
Die Produktiv-Plattform läuft 24/7 auf einem eigenen Linux-VPS (Hetzner Cloud, `systemd` + Caddy HTTPS)
unter [livetradingsignals.de](https://livetradingsignals.de/). Änderungen am lokalen Quellcode
veröffentlichen nicht automatisch die Produktiv-Website.

`.env`, Zugangsdaten, virtuelle Umgebungen, SQLite-Datenbanken, Logs, Caches
und erzeugte Laufzeitdateien werden nicht versioniert. Git ersetzt keine
Datenbank-Backups. Details: [Repository und Einrichtung](platform_v2/docs/operations/source_repository.md).

## Funktionsbereiche

- getrennte Spot-, Futures- und Hedge-Simulationen
- interaktive BTC/USDT Live-Candlestick-Charts (`Lightweight Charts`, Zeichenwerkzeuge, Spotlight-Positionsbox, 15m Auto-Refresh)
- übersichtliche Live-Signals-Ansichten mit visuellem Risk/Reward-Balken und Multi-Timeframe-Kontext
- sichtbare Einstiegsentscheidungen und blockierte Einträge
- simulierte Positionen mit TP, SL und Ergebnisprotokoll
- Portfolio-, Strategie- und Trade-Auswertungen
- Telegram-Bot v2 mit Inline-Menü, Kanal-Filtern (Spot/Futures/Hedge) und direkten Chart-Links
- statisch erzeugte responsive Dashboards mit 15m Auto-Refresh
- tägliche Bitcoin-Nachrichten und Ressourcen
- Diagnostics-, Backup-, Sitemap- und Deployment-Werkzeuge

## Technischer Ansatz

Python verarbeitet Markt- und Systemdaten, verwaltet die Simulationszustände
und erzeugt die öffentlichen Ansichten. HTML, CSS und JavaScript bilden die
statische Benutzeroberfläche. Die internen Module sind nach Spot, Futures,
Hedge, gemeinsam genutzter Infrastruktur und Werkzeugen getrennt.

Aktueller Betriebsstatus, Befehle und nächste Schritte stehen zentral im
[Operating Guide](platform_v2/docs/operations/runbook.md). Technische Detaildokumente
ergänzen diesen Leitfaden; datierte Forschungsberichte sind historische Nachweise.

Wichtige Einstiegspunkte:

- [`platform_v2/spot/spot_system.md`](platform_v2/spot/spot_system.md)
- [`platform_v2/futures/futures_system.md`](platform_v2/futures/futures_system.md)
- [`platform_v2/futures_hedge/futures_hedge_system.md`](platform_v2/futures_hedge/futures_hedge_system.md)
- [`platform_v2/shared/shared_system.md`](platform_v2/shared/shared_system.md)
- [`platform_v2/tools/tools_system.md`](platform_v2/tools/tools_system.md)
- [`platform_v2/docs/operations/runbook.md`](platform_v2/docs/operations/runbook.md)

## Mr.B — öffentliche KI-Projektvertretung

[Knowledge Pack und Pflegeanleitung](platform_v2/docs/product/mr_b/README.md)
gehören zur Projektdokumentation. Die Dateien konfigurieren eine erklärende
Projektvertretung; sie führen keine Handelsaufträge aus.

## Status und Grenzen

Bitcoin Live Signals befindet sich in aktiver Entwicklung. Alle sichtbaren
Handelsergebnisse stammen aus Simulationen und dienen der technischen
Demonstration und Strategieanalyse.

- kein Trading-Bot für fremde Konten
- keine Anlage- oder Finanzberatung
- kein Gewinnversprechen
- keine Behauptung eines bereits bewiesenen profitablen Systems

## Autor

Sandro Abashishvili

[Portfolio](https://sandro-abashishvili.de/) ·
[GitHub](https://github.com/sandroabashishvili) ·
[LinkedIn](https://www.linkedin.com/in/sandro-abashishvili/) ·
[YouTube](https://www.youtube.com/@BitcoinLiveSignalsOfficial) ·
[X (@BTC_LiveSignals)](https://x.com/BTC_LiveSignals) ·
[Facebook](https://www.facebook.com/BitcoinLiveSignalsOfficial)
