# SSTV pro Baofeng UV-5R Mini

**Potřebujete drát připájený uvnitř rádia.** Bez [drátu se zvukem přijímače](https://github.com/MegaTheLEGEND/Open-UV5R-Mini/blob/main/docs/RX-WIRE.md)
na PC6 appka nic nepřijme.

Appka pro rádia s firmwarem [Open UV-5R Mini](https://github.com/MegaTheLEGEND/Open-UV5R-Mini) nebo s jeho verzí
[SQ3A Edition](https://github.com/kosonowski/Open-UV5R-Mini-SQ3A). Přijímá snímky SSTV v módech Robot 36 a PD120, které vysílá ISS, ukazuje je na displeji a
přes Bluetooth je posílá na [webovou stránku](https://uv5r-sstv.ok1cdj.com/), která je ukládá. Appka jen přijímá.

## 📺 [Otevřít webovou appku: uv5r-sstv.ok1cdj.com](https://uv5r-sstv.ok1cdj.com/)

Převezme snímky z rádia přes Bluetooth a uloží je. Stačí Chrome na Androidu nebo na počítači, nic se neinstaluje.

## 📻 [Nainstalovat SSTV do rádia](https://uv5r.sq3a.pl/remote.html?add=ok1cdj/UV-5R-Mini-SSTV#apps)

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-ffdd00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://www.buymeacoffee.com/ok1cdj)

[English](README.md) · [Jak to funguje (anglicky)](INSIDE.md)

| Přijato rádiem | Rádio |
| --- | --- |
| <img src="testcard/received.png" width="400" alt="Přijatý monoskop s OK1CDJ"> | <img src="testcard/radio.jpg" width="220" alt="Rádio s přijatým monoskopem"> |

Vlevo: verze 1.0 v rádiu, Robot 36 z IC-705 na 437,550 MHz do umělé zátěže, jak ho stránka uložila přes Bluetooth 24. 12. 2026.
Vpravo: tentýž snímek na displeji rádia.

**Je to beta.** Vyzkoušená je na jednom rádiu (NRFB, SQ3A Edition 2.2.9b) se signálem z IC-705, stránka na počítači i na telefonu.
Nevyzkoušený je přelet ISS, rádio NRF a původní firmware Open UV-5R Mini.

## Instalace

1. Připájejte drát. Rádio se musí otevřít a pájí se vedle dvou čipů, na vlastní riziko.
2. Nahrajte firmware pro svůj typ rádia, pokud ho v něm ještě nemáte.
3. Otevřete [stránku Apps s předvyplněným repozitářem](https://uv5r.sq3a.pl/remote.html?add=ok1cdj/UV-5R-Mini-SSTV#apps). V části *Apps from other people* stiskněte Add,
   připojte rádio a nainstalujte SSTV. Ručně totéž: vložte `https://github.com/ok1cdj/UV-5R-Mini-SSTV`.
4. V rádiu otevřete SSTV. Chcete-li snímky v telefonu nebo počítači, otevřete v Chromu <https://uv5r-sstv.ok1cdj.com/> a připojte se. iPhone ani
   Firefox Web Bluetooth nemají.

## Zkouška bez ISS

Přehrajte [testcard/robot36.wav](testcard/robot36.wav) (38 s) nebo [testcard/pd120.wav](testcard/pd120.wav) (2 min) přes FM vysílač, který smíte používat, s malým výkonem
do umělé zátěže. Rádio má ukázat monoskop s OK1CDJ jako nahoře. Barevné tečky dělá Bluetooth, které bere 1 až 2 % vzorků.

## Klávesy

| Klávesa | Co dělá |
| --- | --- |
| V/M | ISS na 437,550 MHz, ISS na 145,800 MHz, VFO, zadaná frekvence |
| nahoru, dolů | ladění po 2,5 kHz kvůli Dopplerovu posunu; příjem snímku pokračuje |
| šest číslic | frekvence v kHz |
| MENU | filtry příjmu: ST běžné, FL vypnuté |
| `#` | 128 nebo 320 bodů na řádek pro stránku; 320 je pokusné |
| A/B | jak appka stíhá |
| `*` | smaže snímek |
| EXIT | konec; rádio se vrátí do původního nastavení |

## Přelet ISS

Akce a časy oznamuje ARISS: [upcoming SSTV events](https://www.ariss.org/upcoming-sstv-events.html). Series 36 má začít 31. 12. 2026, Robot 36 na 437,550 MHz,
36 s snímek a 2 minuty pauza.

Na 437,550 MHz je signál posunutý až o 10 kHz. Na přelet stačí tři polohy:

- **+7,5** (třikrát nahoru), dokud se ISS blíží,
- **0** kolem nejvyššího bodu,
- **−7,5** na konci.

Se silným signálem začal šum při rozladění o 10 kHz. Slabý signál nejspíš snese méně: když šumí, zkuste krok na jednu nebo druhou stranu. Snímek Robot 36
pokračuje i po výpadku signálu až 12 s. Pomůže směrová anténa na 70 cm.

Rádio si snímek pamatuje jen do začátku dalšího, nechte proto stránku připojenou.

## Napište, jak to dopadlo

Založte [issue](https://github.com/ok1cdj/UV-5R-Mini-SSTV/issues), klidně česky: typ rádia (NRF nebo NRFB), verze firmwaru, frekvence a snímek, pokud nějaký je. Když je
snímek špatný, stiskněte při příjmu A/B a opište oba řádky. Vítané jsou i úpravy, [INSIDE.md](INSIDE.md) popisuje sestavení a testy.

## Licence

[Licence Open UV-5R Mini](LICENSE.md): MIT s Commons Clause a podmínkou uvést původ. Appku smíte používat, měnit a sdílet, ne prodávat. Je
udělaná pro [Open UV-5R Mini](https://github.com/MegaTheLEGEND/Open-UV5R-Mini) od MegaTheLEGEND a přispěvatelů a používá jeho rozhraní.

73, OK1CDJ
