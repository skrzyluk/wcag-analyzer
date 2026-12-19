## Co zmienia ten PR

<!-- 1–3 zdania + numer issue (Closes #…) -->

## Bramki (PR do `master`)

CI (pytest, build frontendu, licencje) musi być zielone. Zaznacz bramkę wydania, której dotyczy zmiana.

**G1 — każde publiczne wydanie**
- [ ] Brak automatycznego statusu „zgodna”, mianownik 50, zastrzeżenie na stronie 1 każdego formatu
- [ ] Token `X-App-Token` na `/api/*`, TrustedHost, brak CORS (testy 401/400 zielone)
- [ ] Formuły w XLSX zapisywane jako tekst (test zielony)
- [ ] `LICENSE` i `THIRD_PARTY_NOTICES.txt` aktualne, w paczce
- [ ] Build tylko z CI: `requirements.lock`, `--smoke`, SHA256, atestacja
- [ ] Zero telemetrii, brak auto-aktualizacji
- [ ] README: pokrycie, „Ograniczenia”, „Prywatność”, SmartScreen
- [ ] Ręczny test na czystym Windows 10/11

**G2 — wydania z silnikiem przeglądarki (pre-release)**
- [ ] Systemowy Edge, `axe.min.js` niezmieniony, MPL-2.0 w notkach
- [ ] Deduplikacja wyników z testami; `incomplete` → „Do ręcznej weryfikacji”
- [ ] MHTML offline (`route.fulfill`), URL: blokada loopback/prywatnych IP/portu API
- [ ] Jawny fallback silnika; strona niezbadana = „nie zbadano”
- [ ] Crawler: 1 żądanie/s, 100 stron, głębokość 3, robots.txt, „Przerwij i zapisz”

**G3 — promocja do stabilnego wydania**
- [ ] Crawl 100 stron bez błędu
- [ ] Zero zgłoszonych błędnych złączeń w deduplikacji
- [ ] Co najmniej 2 tygodnie pre-release bez krytycznych zgłoszeń
- [ ] Ręczne sprawdzanie aktualizacji z notą prywatności
- [ ] Rozróżnienie podmiot publiczny / EAA w raporcie
