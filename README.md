# WCAG 2.1 AA Analyzer

Aplikacja desktopowa dla Windows, która wykonuje **automatyczne testy dostępności** stron internetowych według WCAG 2.1 na poziomie AA: zapisanych stron (pliki `.mhtml` / `.mht`, bez internetu) albo stron pod podanymi adresami URL.

> **To nie jest audyt zgodności.** Testy automatyczne wykrywają tylko część problemów. Raport nie może być jedyną podstawą deklaracji dostępności (ustawa z 4 kwietnia 2019 r.); status deklaracji ustala audytor po weryfikacji ręcznej.

---

## Spis treści

1. [Co sprawdza](#co-sprawdza)
2. [Ograniczenia](#ograniczenia)
3. [Prywatność](#prywatność)
4. [Pobranie i weryfikacja pliku](#pobranie-i-weryfikacja-pliku)
5. [Użytkowanie](#użytkowanie)
6. [Uruchomienie ze źródeł](#uruchomienie-ze-źródeł)
7. [Licencja](#licencja)

---

## Co sprawdza

Aplikacja ma **20 reguł automatycznych**, po jednej na kryterium sukcesu (z 50 kryteriów WCAG 2.1 na poziomach A i AA):

| Zasada | Kryteria sprawdzane automatycznie |
| --- | --- |
| Postrzegalność | 1.1.1 Treść nietekstowa · 1.3.1 Informacje i relacje · 1.3.2 Zrozumiała kolejność · 1.3.4 Orientacja · 1.3.5 Określenie pożądanej wartości · 1.4.1 Użycie koloru · 1.4.3 Kontrast (minimalny) |
| Funkcjonalność | 2.1.1 Klawiatura · 2.4.1 Możliwość pominięcia bloków · 2.4.2 Tytuł strony · 2.4.3 Kolejność fokusu · 2.4.4 Cel łącza (w kontekście) · 2.4.6 Nagłówki i etykiety |
| Zrozumiałość | 3.1.1 Język strony · 3.1.2 Język części · 3.2.1 Po otrzymaniu fokusu · 3.3.1 Identyfikacja błędu · 3.3.2 Etykiety lub instrukcje |
| Solidność | 4.1.1 Poprawność kodu · 4.1.2 Nazwa, rola, wartość |

Strony są otwierane w przeglądarce **Microsoft Edge** (bez okna) i dodatkowo badane biblioteką **[axe-core](https://github.com/dequelabs/axe-core) 4.14.1** — to ona sprawdza kontrast i reguły ARIA na wyrenderowanej stronie. Ten sam element zgłoszony przez obie reguły pojawia się w raporcie raz. Gdy Edge nie uruchomi się, pliki MHTML są badane samymi regułami własnymi, a raport mówi to wprost (wiersz „Silnik analizy”). Wyniki axe „incomplete” trafiają do raportu jako „Do ręcznej weryfikacji”.

Wynik:

- **Raport zbiorczy** z audytu folderu lub listy adresów: `Audyt_WCAG_zbiorczy.xlsx` (Podsumowanie, arkusz na każdą stronę, „Wszystkie problemy” z selektorem elementu, „Pokrycie” 50 kryteriów z podpowiedzią „Nie dotyczy?”, Legenda) i `Audyt_WCAG_zbiorczy.docx`. Strona, której nie udało się zbadać, jest wymieniona jako „Nie zbadano”.
- **Raport pojedynczego pliku** z eksportem do HTML, PDF, JSON, XLSX, DOCX i Markdown.
- **Projekt deklaracji dostępności** z polem statusu do uzupełnienia przez audytora.

## Ograniczenia

- **30 z 50 kryteriów nie jest sprawdzanych automatycznie** — m.in. napisy i audiodeskrypcja (1.2.x), zmiana rozmiaru tekstu i dopasowanie do ekranu (1.4.4, 1.4.10), kontrast elementów nietekstowych (1.4.11), pułapka klawiaturowa (2.1.2), widoczny fokus (2.4.7), spójna nawigacja (3.2.3, 3.2.4). Wymagają testu ręcznego.
- Nawet sprawdzane kryteria są testowane tylko częściowo. Możliwe są wyniki fałszywie pozytywne i przeoczenia (np. kontrast tekstu na obrazku czy gradiencie — axe zgłasza je do ręcznej weryfikacji).
- Plik MHTML jest otwierany bez internetu: zasoby, których nie ma w archiwum, nie są pobierane (ich liczba jest w opisie arkusza strony). Treść ładowana skryptami po zapisaniu strony nie jest widoczna.
- Brak naruszeń w raporcie **nie oznacza zgodności** z WCAG 2.1 AA.
- Aplikacja działa tylko w języku polskim i tylko w systemie Windows 10/11 (z WebView2 i Microsoft Edge, wbudowanymi w Windows 11).

## Prywatność

- Wszystko dzieje się **lokalnie** na Twoim komputerze. Pliki MHTML i raporty nie są nigdzie wysyłane; plik MHTML jest otwierany w przeglądarce bez dostępu do sieci.
- Aplikacja **nie wysyła telemetrii**, statystyk użycia ani raportów błędów. Test `backend/tests/test_distribution.py` pilnuje, żeby w kodzie nie pojawił się klient HTTP ani eksporter telemetrii.
- Połączenia z internetem są tylko dwa i oba uruchamiasz sam:
  - **audyt adresów URL** — Edge otwiera podane strony tak jak zwykła przeglądarka (serwery tych stron widzą Twój adres IP). Adresy lokalne i z sieci prywatnej (`127.0.0.1`, `192.168.x.x` itd.) są blokowane, pobieranie plików, service workery i WebSockety są wyłączone, a każda strona otwiera się w czystym profilu bez ciasteczek;
  - przycisk **„Sprawdź aktualizacje”** na dole okna — pyta `api.github.com` o najnowsze wydanie. GitHub widzi wtedy Twój adres IP; dane o audytach i plikach nie są wysyłane.
- Serwer analizy nasłuchuje tylko na `127.0.0.1` (losowy port) i przyjmuje żądania wyłącznie z okna aplikacji (token generowany przy każdym starcie).
- Na dysku zostają tylko: wyniki audytu na Pulpicie (`Wynik audytu RRRR-MM-DD`) i wybrany motyw (`%APPDATA%\WCAG-Analyzer\theme.txt`).

## Pobranie i weryfikacja pliku

Aplikację pobierasz ze strony [Releases](https://github.com/skrzyluk/wcag-analyzer/releases), w jednej z dwóch postaci:

- **`WCAG-Analyzer-Setup-vX.Y.Z.exe`** (zalecane) — instalator bez uprawnień administratora: instaluje do `%LOCALAPPDATA%\Programs\WCAG-Analyzer`, dodaje skrót w Menu Start i deinstalator (Ustawienia → Aplikacje).
- **`WCAG-Analyzer-vX.Y.Z.zip`** — wersja przenośna, bez instalacji.

Przy każdym wydaniu jest plik `SHA256SUMS.txt` z sumami kontrolnymi obu plików.

**1. Sprawdź sumę SHA256** (PowerShell, w folderze z pobranym plikiem):

```powershell
Get-FileHash .\WCAG-Analyzer-* -Algorithm SHA256
```

Wynik (`Hash`) musi być identyczny z sumą w pliku `SHA256SUMS.txt` z wydania. Jeśli się różni — nie uruchamiaj pliku i pobierz go ponownie.
Paczkę zbudowało GitHub Actions; pochodzenie potwierdza też `gh attestation verify <plik> --repo skrzyluk/wcag-analyzer`.

Wersję ZIP rozpakuj do dowolnego folderu i uruchom `WCAG-Analyzer.exe` z folderu `WCAG-Analyzer`.

**2. Ostrzeżenie SmartScreen.** Plik nie ma płatnego podpisu cyfrowego, więc przy pierwszym uruchomieniu Windows może pokazać okno „System Windows ochronił ten komputer”. Po sprawdzeniu sumy SHA256 kliknij **Więcej informacji → Uruchom mimo to**.

## Użytkowanie

### Audyt folderu

1. Kliknij **„Wybierz folder…”** i wskaż folder — analizowane są wszystkie `.mhtml` / `.mht` z folderu i podfolderów.
2. Postęp widać w tabeli pod przyciskiem.
3. Wynik trafia na **Pulpit** do folderu **`Wynik audytu RRRR-MM-DD`** (kolejny audyt tego samego dnia: `… (2)`):

```
Pulpit\Wynik audytu 2026-12-18\
├── Audyt_WCAG_zbiorczy.xlsx   # arkusz na każdy plik + Legenda
└── Audyt_WCAG_zbiorczy.docx   # wszystkie błędy, przy każdym nazwa pliku źródłowego
```

### Audyt adresów URL

Wpisz adresy stron (jeden w wierszu, najwyżej 100) i kliknij **„Zbadaj adresy”**. Wynik trafia na Pulpit tak samo jak przy audycie folderu.

### Audyt całego serwisu

Zaznacz **„Cały serwis od tego adresu”**, wpisz adres startowy i kliknij **„Zbadaj serwis”**. Aplikacja czyta najpierw `sitemap.xml`, potem przechodzi po linkach na tym samym hoście (tylko zwykłe otwarcie strony, formularze nie są wysyłane). Żeby nie obciążać cudzego serwera, ma stałe limity: **100 stron, głębokość 3, jedna strona na sekundę** (lub wolniej, jeśli tak każe `Crawl-delay`). Przedstawia się jako `WCAG-Analyzer/<wersja> (+https://github.com/skrzyluk/wcag-analyzer)`.

- `robots.txt` jest respektowany. Pole **„Mam zgodę właściciela serwisu”** pozwala go pominąć — raport zawsze to odnotowuje.
- **„Przerwij i zapisz”** kończy audyt w dowolnej chwili i zapisuje raport z dotychczas zbadanych stron.
- Raport ma sekcję zakresu („Zbadano N z M adresów”) i arkusz **„Pominięte adresy”** z powodem pominięcia (plik zamiast strony, robots.txt, głębokość, limit, przerwanie).

### Pojedynczy plik

Przeciągnij plik na pole uploadu. Po analizie raport pokazuje liczbę kryteriów z naruszeniami, listę błędów z opisem, rekomendacją naprawy i fragmentem kodu HTML. Eksport: HTML, PDF, JSON, XLSX, DOCX, Markdown.

## Uruchomienie ze źródeł

Wymagania: Windows 10/11, Python 3.10+, Node.js 18+.

```powershell
git clone https://github.com/skrzyluk/wcag-analyzer.git
cd wcag-analyzer

cd backend
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python -m pytest
cd ..\frontend
npm install
npm run build
cd ..
```

- **`start.bat`** — otwiera okno aplikacji (frontend budowany automatycznie).
- **`.\build_exe.ps1`** — buduje folder `backend\dist\WCAG-Analyzer\` (plik `WCAG-Analyzer.exe` + biblioteki) razem z `LICENSE` i `THIRD_PARTY_NOTICES.txt`. Budowanie zatrzymuje się, jeśli któraś zależność ma licencję GPL/AGPL (poza PyInstallerem, który ma wyjątek dla budowanych programów).
- **`.\start.ps1`** — tryb deweloperski: backend na `http://localhost:8000`, frontend z hot reload na `http://localhost:5173`. API wymaga nagłówka `X-App-Token`: przy ręcznym starcie ustaw w obu terminalach ten sam token — `WCAG_API_TOKEN` dla backendu i `VITE_API_TOKEN` dla frontendu (`start.ps1` robi to sam). Przycisk wyboru folderu działa tylko w oknie desktopowym.

Struktura:

```
backend/    FastAPI + Python: parser MHTML, reguły WCAG (app/core), raporty (app/services), okno (desktop.py)
frontend/   Vue 3 + Vite + Pinia
scripts/    third_party_notices.py — licencje zależności
```

Błędy i pomysły: [GitHub Issues](https://github.com/skrzyluk/wcag-analyzer/issues).

## Licencja

[MIT](./LICENSE). Licencje komponentów zewnętrznych: [THIRD_PARTY_NOTICES.txt](./THIRD_PARTY_NOTICES.txt) (generowany przez `scripts/third_party_notices.py`).
